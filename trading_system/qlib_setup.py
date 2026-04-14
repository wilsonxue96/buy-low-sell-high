"""
Qlib初始化和数据集创建

提供单例模式的Qlib初始化和Alpha158数据集工厂函数。
v2.2: 新增 TaskConfig 支持，统一单股/截面/周频数据集创建。
"""

import os
import threading
import numpy as np
import pandas as pd
from typing import Dict, Any, Optional, Union, overload

from qlib.config import REG_CN, C as QLIB_CONFIG
import qlib
from qlib.data.dataset import DatasetH, TSDatasetH
from qlib.data.dataset.processor import Processor

from .config import data_config, TaskConfig, TaskType


class ClipValues(Processor):
    """
    Clip feature values to a specified range to handle infinities and extreme outliers.

    Used after standardization to prevent ±inf from zero-variance features and
    cap extreme z-scores that could break models (XGBoost, RandomForest).
    """

    def __init__(self, clip_min: float = -10.0, clip_max: float = 10.0):
        self.clip_min = clip_min
        self.clip_max = clip_max

    def __call__(self, df: pd.DataFrame) -> pd.DataFrame:
        numeric_cols = df.select_dtypes(include=[np.float32, np.float64]).columns
        if len(numeric_cols) > 0:
            df.loc[:, numeric_cols] = df[numeric_cols].clip(
                lower=self.clip_min, upper=self.clip_max
            )
        return df


_qlib_lock = threading.Lock()
_qlib_initialized = False


def init_qlib(provider_uri: Optional[str] = None, region = None) -> None:
    """
    初始化Qlib环境（单例模式）

    多次调用只会实际初始化一次。使用线程锁确保线程安全。

    Parameters:
    -----------
    provider_uri : str, optional
        Qlib数据目录，默认使用配置中的 QLIB_DIR
    region : Qlib region, optional
        区域配置，默认使用 REG_CN
    """
    global _qlib_initialized

    if _qlib_initialized:
        return

    with _qlib_lock:
        if _qlib_initialized:
            return

        provider_uri = provider_uri or data_config.QLIB_DIR
        region = region or REG_CN

        # Limit qlib parallel workers to avoid WinError 1455 (pagefile exhaustion)
        # on Windows when subprocesses simultaneously load torch CUDA DLLs
        qlib.init(provider_uri=provider_uri, region=region,
                  kernels=1,  # Use 1 worker to avoid subprocess torch DLL loading
                  joblib_backend="threading",  # Use threads instead of processes
        )
        _qlib_initialized = True


def reset_qlib() -> None:
    """
    重置Qlib初始化状态（主要用于测试）
    """
    global _qlib_initialized
    with _qlib_lock:
        _qlib_initialized = False


def _resolve_task_params(
    task: Optional[TaskConfig] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    fit_start_time: Optional[str] = None,
    fit_end_time: Optional[str] = None,
    market: Optional[str] = None,
    segments: Optional[Dict[str, tuple]] = None,
    learn_processors: Optional[list] = None,
    label_expr: Optional[str] = None,
) -> Dict[str, Any]:
    """
    解析参数：优先使用 TaskConfig，否则使用单独参数（向后兼容）

    自动根据 task_type 配置 label_expr、learn_processors、instruments/market。
    """
    if task is not None:
        # Parse from TaskConfig
        segments = segments or {
            "train": (task.train_start, task.train_end),
            "valid": (task.valid_start, task.valid_end),
            "test": (task.test_start, task.test_end),
        }
        start_time = start_time or task.train_start
        fit_start_time = fit_start_time or task.train_start
        fit_end_time = fit_end_time or task.train_end
        label_expr = label_expr if label_expr is not None else task.label_expr

        # Only cross-sectional supported
        instruments = None
        market_param = market if market is not None else task.market
        if learn_processors is None:
            learn_processors = [
                {"class": "DropnaLabel"},
            ]
    else:
        # 向后兼容：使用单独参数
        instruments = None
        market_param = market or "csi300"
        if learn_processors is None:
            learn_processors = [
                {"class": "DropnaLabel"},
            ]

    # 自动从 segments 推断 end_time
    if segments:
        all_end_times = [seg[1] for seg in segments.values()]
        max_end_time = max(all_end_times)
        if end_time is None or end_time < max_end_time:
            end_time = max_end_time

    fit_start_time = fit_start_time or start_time
    fit_end_time = fit_end_time or end_time

    return {
        "start_time": start_time,
        "end_time": end_time,
        "fit_start_time": fit_start_time,
        "fit_end_time": fit_end_time,
        "market": market_param,
        "instruments": instruments,
        "segments": segments,
        "learn_processors": learn_processors,
        "label_expr": label_expr,
    }


@overload
def create_alpha158_dataset(task_or_start: TaskConfig) -> DatasetH: ...


@overload
def create_alpha158_dataset(
    task_or_start: str,
    end_time: str,
    fit_start_time: Optional[str] = None,
    fit_end_time: Optional[str] = None,
    market: str = "csi300",
    segments: Optional[Dict[str, tuple]] = None,
    learn_processors: Optional[list] = None,
    label_expr: Optional[str] = None,
) -> DatasetH: ...


def create_alpha158_dataset(
    task_or_start: Union[TaskConfig, str],
    end_time: Optional[str] = None,
    fit_start_time: Optional[str] = None,
    fit_end_time: Optional[str] = None,
    market: Optional[str] = None,
    segments: Optional[Dict[str, tuple]] = None,
    learn_processors: Optional[list] = None,
    label_expr: Optional[str] = None,
) -> DatasetH:
    """
    工厂函数：创建Alpha158数据集

    支持两种调用方式：
    1. TaskConfig 模式：create_alpha158_dataset(task_config)
    2. 传统参数模式：create_alpha158_dataset(start_time, end_time, ...)（向后兼容）

    自动根据 task_type 配置：
    - SINGLE_STOCK: instruments 列表 + DropnaLabel
    - CROSS_SECTIONAL: market 字符串 + DropnaLabel + CSZScoreNorm + ClipValues

    Parameters
    ----------
    task_or_start : TaskConfig | str
        TaskConfig 对象或 start_time 字符串（向后兼容）
    end_time : str, optional
        数据结束时间（传统模式必填）
    fit_start_time : str, optional
        特征拟合起始时间
    fit_end_time : str, optional
        特征拟合结束时间
    market : str, optional
        股票池（截面模式）
    segments : dict, optional
        数据集分段
    learn_processors : list, optional
        学习处理器列表（覆盖自动配置）
    label_expr : str, optional
        自定义标签表达式（覆盖自动配置）

    Returns
    -------
    DatasetH : Qlib数据集对象
    """
    # 解析参数
    if isinstance(task_or_start, TaskConfig):
        params = _resolve_task_params(
            task=task_or_start,
            end_time=end_time,
            fit_start_time=fit_start_time,
            fit_end_time=fit_end_time,
            market=market,
            segments=segments,
            learn_processors=learn_processors,
            label_expr=label_expr,
        )
    else:
        # 向后兼容：传统参数模式
        params = _resolve_task_params(
            task=None,
            start_time=task_or_start,
            end_time=end_time,
            fit_start_time=fit_start_time,
            fit_end_time=fit_end_time,
            market=market,
            segments=segments,
            learn_processors=learn_processors,
            label_expr=label_expr,
        )

    # 构建 data_handler_config
    data_handler_config: Dict[str, Any] = {
        "start_time": params["start_time"],
        "end_time": params["end_time"],
        "fit_start_time": params["fit_start_time"],
        "fit_end_time": params["fit_end_time"],
        "learn_processors": params["learn_processors"],
    }

    # 配置 instruments 或 market
    if params["instruments"] is not None:
        data_handler_config["instruments"] = params["instruments"]
    else:
        data_handler_config["instruments"] = {
            "market": params["market"],
            "filter_pipe": [],
        }

    # 配置自定义标签
    if params["label_expr"] is not None:
        data_handler_config["label"] = [params["label_expr"]]

    # 默认 segments
    if params["segments"] is None:
        params["segments"] = {"test": (params["start_time"], params["end_time"])}

    dataset = DatasetH(
        handler={
            "class": "Alpha158",
            "module_path": "qlib.contrib.data.handler",
            "kwargs": data_handler_config,
        },
        segments=params["segments"],
    )

    return dataset


def create_dataset_from_task(task: TaskConfig) -> DatasetH:
    """
    从 TaskConfig 创建数据集的便捷函数

    等价于 create_alpha158_dataset(task)，但语义更清晰。

    Parameters
    ----------
    task : TaskConfig
        任务配置对象

    Returns
    -------
    DatasetH : Qlib数据集对象
    """
    return create_alpha158_dataset(task)


def create_alpha360_dataset(
    start_time: str,
    end_time: str,
    fit_start_time: Optional[str] = None,
    fit_end_time: Optional[str] = None,
    market: str = "csi300",
    segments: Optional[Dict[str, tuple]] = None,
    label_expr: Optional[str] = None,
    step_len: int = 30,
) -> TSDatasetH:
    """
    创建 Alpha360 数据集（原始 OHLCV + 时间序列特征）

    Alpha360 包含 360 个特征（60 天的 OHLCV 数据），适合深度学习模型
    （LSTM/GRU/ALSTM/Transformer）捕捉时间序列模式。

    使用 TSDatasetH 包装，为每个样本生成 step_len 长度的时间窗口。

    Parameters
    ----------
    start_time : str
        数据起始时间
    end_time : str
        数据结束时间
    fit_start_time : str, optional
        特征拟合起始时间
    fit_end_time : str, optional
        特征拟合结束时间
    market : str
        股票池
    segments : dict, optional
        数据集分段
    label_expr : str, optional
        自定义标签表达式
    step_len : int
        时间窗口长度（默认 30 个交易日）

    Returns
    -------
    TSDatasetH : Qlib时间序列数据集对象
    """
    if segments is None:
        segments = {"test": (start_time, end_time)}

    fit_start_time = fit_start_time or start_time
    fit_end_time = fit_end_time or end_time

    data_handler_config: Dict[str, Any] = {
        "start_time": start_time,
        "end_time": end_time,
        "fit_start_time": fit_start_time,
        "fit_end_time": fit_end_time,
        "instruments": {"market": market, "filter_pipe": []},
    }

    if label_expr is not None:
        data_handler_config["label"] = [label_expr]

    base_handler = {
        "class": "Alpha360",
        "module_path": "qlib.contrib.data.handler",
        "kwargs": data_handler_config,
    }

    return TSDatasetH(
        handler=base_handler,
        segments=segments,
        step_len=step_len,
    )
