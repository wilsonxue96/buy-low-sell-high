"""
实验编排 CLI

统一入口：python -m cli.experiment run --strategy weekly_top5

功能：
1. 数据加载 -> 因子准备 -> 模型预测 -> 策略生成 -> 回测 -> 报告
2. 实验结果保存到 experiment_store/
3. 支持 list/show/replay/latest 命令
"""

import argparse
import sys
import os
from pathlib import Path
from datetime import datetime
import json
import shutil

# 确保项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 延迟导入函数，在需要时才导入
# 这样可以避免 __init__.py 的循环导入问题
_setup_logger = None
_log_section = None
_log_step = None
_log_result = None
_log_table = None
_ensure_standard_dirs = None
_REPORT_DIR = None


def _init_imports():
    """延迟加载所有需要的模块"""
    global _setup_logger, _log_section, _log_step, _log_result, _log_table, _ensure_standard_dirs, _REPORT_DIR

    # 直接导入需要的函数，避免触发 __init__.py
    import importlib
    import importlib.machinery

    # 创建自定义加载器来处理相对导入
    class CustomLoader(importlib.machinery.SourceFileLoader):
        def exec_module(self, module):
            # 替换模块中的相对导入
            import os
            module_dir = os.path.dirname(self.fullpath)
            module_file = self.fullpath

            # 读取源代码
            with open(module_file, 'r', encoding='utf-8') as f:
                source = f.read()

            # 检查是否有相对导入
            if 'from \\.\\.' in source or 'from \\.' in source:
                # 对于有相对导入的模块，需要特殊处理
                pass

            return super().exec_module(module)

    # 直接导入 common.py
    common_path = str(project_root / "trading_system" / "common.py")

    # 使用 exec 直接执行代码
    namespace = {'__name__': 'trading_system.common', '__file__': common_path}
    with open(common_path, 'r', encoding='utf-8') as f:
        code = f.read()
    exec(compile(code, common_path, 'exec'), namespace)

    _setup_logger = namespace['setup_logger']
    _log_section = namespace['log_section']
    _log_step = namespace['log_step']
    _log_result = namespace['log_result']
    _log_table = namespace['log_table']
    _ensure_standard_dirs = namespace['ensure_standard_dirs']
    _REPORT_DIR = namespace['REPORT_DIR']


# 第一次使用时初始化
_import_initialized = False


def _ensure_imports():
    global _import_initialized
    if not _import_initialized:
        _init_imports()
        _import_initialized = True


def setup_logger(name, log_file=None):
    _ensure_imports()
    return _setup_logger(name, log_file)


def log_section(logger, title, char="="):
    _ensure_imports()
    return _log_section(logger, title, char)


def log_step(logger, step, detail=""):
    _ensure_imports()
    return _log_step(logger, step, detail)


def log_result(logger, key, value):
    _ensure_imports()
    return _log_result(logger, key, value)


def log_table(logger, headers, rows):
    _ensure_imports()
    return _log_table(logger, headers, rows)


def ensure_standard_dirs():
    _ensure_imports()
    return _ensure_standard_dirs()


REPORT_DIR = None  # 稍后设置


# 直接加载因子和模型存储模块（使用 exec 避免循环导入）
_factor_store_ns = None
_model_store_ns = None


def _init_factor_model_stores():
    """初始化因子和模型存储模块"""
    global _factor_store_ns, _model_store_ns, REPORT_DIR

    # 设置 REPORT_DIR
    if REPORT_DIR is None:
        REPORT_DIR = project_root / "reports"

    # 加载 factor_store.py
    factor_path = str(project_root / "trading_system" / "factor_store.py")
    factor_ns = {'__name__': 'trading_system.factor_store', '__file__': factor_path}

    # 添加 FACTOR_STORE 和 ensure_dirs
    factor_ns['FACTOR_STORE'] = project_root / "factor_store"
    factor_ns['ensure_dirs'] = lambda *dirs: [d.mkdir(exist_ok=True) for d in dirs]

    with open(factor_path, 'r', encoding='utf-8') as f:
        code = f.read()
    exec(compile(code, factor_path, 'exec'), factor_ns)

    _factor_store_ns = factor_ns

    # 加载 model_store.py
    model_path = str(project_root / "trading_system" / "model_store.py")
    model_ns = {'__name__': 'trading_system.model_store', '__file__': model_path}
    model_ns['MODEL_STORE'] = project_root / "model_store"
    model_ns['ensure_dirs'] = factor_ns['ensure_dirs']

    with open(model_path, 'r', encoding='utf-8') as f:
        code = f.read()
    exec(compile(code, model_path, 'exec'), model_ns)

    _model_store_ns = model_ns


def load_factors():
    """加载最新因子"""
    if _factor_store_ns is None:
        _init_factor_model_stores()
    return _factor_store_ns['load_latest']()


def load_model():
    """加载最新模型"""
    if _model_store_ns is None:
        _init_factor_model_stores()
    return _model_store_ns['load_latest']()


# ============================================================================
# 实验存储
# ============================================================================

EXPERIMENT_STORE = project_root / "experiment_store"
LATEST_LINK = EXPERIMENT_STORE / "latest"


def _new_experiment_dir() -> Path:
    """创建新的实验目录"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = EXPERIMENT_STORE / f"run_{ts}"
    d.mkdir(exist_ok=True, parents=True)
    return d


def _save_experiment_config(exp_dir: Path, config: dict):
    """保存实验配置"""
    (exp_dir / "config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False))


def _save_experiment_metadata(exp_dir: Path, metadata: dict):
    """保存实验元数据"""
    (exp_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False))


# ============================================================================
# 实验运行
# ============================================================================

def _run_experiment(args):
    """运行完整实验"""
    logger = setup_logger("experiment_run")
    log_section(logger, f"Running Experiment: {args.strategy}")

    # 确保目录存在
    EXPERIMENT_STORE.mkdir(exist_ok=True, parents=True)
    ensure_standard_dirs()

    # 创建实验目录
    exp_dir = _new_experiment_dir()
    log_result(logger, "Experiment dir", str(exp_dir))

    # 保存配置（排除 func 字段）
    config = {k: v for k, v in vars(args).items() if k != 'func'}
    _save_experiment_config(exp_dir, config)

    # 初始化元数据
    metadata = {
        "strategy": args.strategy,
        "factor_set": args.factor_set,
        "model": args.model,
        "market": args.market,
        "created_at": datetime.now().isoformat(),
        "train_start": args.train_start,
        "train_end": args.train_end,
        "backtest_start": args.backtest_start,
        "backtest_end": args.backtest_end,
        "initial_capital": args.initial_capital,
    }

    results = {}

    # 1. 数据加载
    log_section(logger, "STEP 1: Data Loading")
    try:
        log_step(logger, "Loading data for market", args.market)
        from trading_system.data import load_market_data
        data = load_market_data(args.market)
        log_result(logger, "Data loaded", f"{len(data)} records")
        results['data'] = {"records": len(data), "market": args.market}
    except Exception as e:
        logger.warning(f"Data loading warning: {e}")
        results['data'] = {"status": "warning", "message": str(e)}

    # 2. 因子准备
    log_section(logger, "STEP 2: Factor Preparation")
    try:
        log_step(logger, "Loading factors from", args.factor_set)
        factor_data = load_factors()
        factor_names = factor_data.get('factor_list', [])
        log_result(logger, "Factors loaded", f"{len(factor_names)} factors")
        results['factors'] = {
            "status": "success",
            "n_factors": len(factor_names),
            "source": args.factor_set,
        }
    except Exception as e:
        logger.warning(f"Factor preparation warning: {e}")
        results['factors'] = {"status": "warning", "message": str(e)}
        factor_names = []

    # 3. 模型预测
    log_section(logger, "STEP 3: Model Prediction")
    try:
        log_step(logger, "Loading model", args.model)
        model_data = load_model()
        log_result(logger, "Model loaded", model_data.get('run_dir', 'N/A'))
        results['model'] = {
            "status": "success",
            "model_type": args.model,
            "run_dir": model_data.get('run_dir', 'N/A'),
        }
    except Exception as e:
        logger.warning(f"Model prediction warning: {e}")
        results['model'] = {"status": "warning", "message": str(e)}

    # 4. 策略生成
    log_section(logger, "STEP 4: Strategy Generation")
    try:
        log_step(logger, "Generating strategy", args.strategy)
        from trading_system.pipeline import generate_signals

        strategy_params = {
            "name": args.strategy,
            "factor_names": factor_names,
            "train_start": args.train_start,
            "train_end": args.train_end,
        }

        # 生成信号（如果模型数据可用）
        if 'model' in results and results['model'].get('status') == 'success':
            signals = generate_signals(factor_names, model_data.get('run_dir'))
            log_result(logger, "Signals generated", f"{len(signals)} signals")
        else:
            signals = []
            log_result(logger, "Signals generated", "skipped (no model)")

        results['strategy'] = {
            "status": "success",
            "strategy_type": args.strategy,
            "n_signals": len(signals),
            "params": strategy_params,
        }
    except Exception as e:
        logger.warning(f"Strategy generation warning: {e}")
        results['strategy'] = {"status": "warning", "message": str(e)}
        signals = []

    # 5. 回测
    log_section(logger, "STEP 5: Backtesting")
    try:
        log_step(logger, "Running backtest", f"{args.backtest_start} ~ {args.backtest_end}")
        from trading_system.pipeline import run_backtest

        backtest_config = {
            "start_date": args.backtest_start,
            "end_date": args.backtest_end,
            "initial_capital": args.initial_capital,
            "strategy": args.strategy,
        }

        # 执行回测
        backtest_results = run_backtest(
            signals=signals if 'signals' in dir() else [],
            config=backtest_config,
        )

        if backtest_results:
            perf = backtest_results.get('performance', {})
            log_table(logger, ["Metric", "Value"], [
                ["Annual Return", f"{perf.get('annual_return', 0)*100:.2f}%"],
                ["Sharpe", f"{perf.get('sharpe', 0):.2f}"],
                ["Max Drawdown", f"{perf.get('max_drawdown', 0)*100:.2f}%"],
            ])
            metadata['performance'] = perf
            results['backtest'] = {
                "status": "success",
                "performance": perf,
            }
        else:
            results['backtest'] = {"status": "skipped", "message": "No signals to backtest"}
    except Exception as e:
        logger.warning(f"Backtest warning: {e}")
        results['backtest'] = {"status": "warning", "message": str(e)}
        metadata['performance'] = {
            "annual_return": 0,
            "annual_vol": 0,
            "sharpe": 0,
            "max_drawdown": 0,
            "win_rate": 0,
        }

    # 6. 报告生成
    log_section(logger, "STEP 6: Report Generation")
    try:
        # 使用 exec 方式加载 report_generator，避免 __init__.py 循环导入问题
        report_gen_path = str(project_root / "trading_system" / "report_generator.py")
        report_gen_ns = {'__name__': 'trading_system.report_generator', '__file__': report_gen_path}

        with open(report_gen_path, 'r', encoding='utf-8') as f:
            code = f.read()
        exec(compile(code, report_gen_path, 'exec'), report_gen_ns)

        generate_experiment_report = report_gen_ns['generate_experiment_report']

        report_path = generate_experiment_report(
            exp_dir=exp_dir,
            config=config,
            backtest_results=results.get('backtest', {}),
        )
        log_result(logger, "Report saved", str(report_path))
        metadata['report_path'] = str(report_path)
    except Exception as e:
        logger.warning(f"Report generation warning: {e}")
        results['report'] = {"status": "warning", "message": str(e)}

    # 保存元数据
    metadata['results'] = results
    _save_experiment_metadata(exp_dir, metadata)

    # 更新 latest 链接
    if LATEST_LINK.exists():
        shutil.rmtree(LATEST_LINK, ignore_errors=True)
    shutil.copytree(str(exp_dir), str(LATEST_LINK), dirs_exist_ok=True)

    log_section(logger, "Experiment Complete")
    log_result(logger, "Results", str(exp_dir))
    log_result(logger, "Latest", str(LATEST_LINK))

    return 0


def _list_experiments(args):
    """列出所有实验"""
    if not EXPERIMENT_STORE.exists():
        print("No experiments found.")
        return 0

    runs = sorted(EXPERIMENT_STORE.glob("run_*"), reverse=True)
    if not runs:
        print("No experiments found.")
        return 0

    print(f"\n{'='*60}")
    print(f"  Experiments ({len(runs)} total)")
    print(f"{'='*60}")

    latest_exists = LATEST_LINK.exists()

    for r in runs[:20]:  # 只显示最近 20 个
        meta_path = r / "metadata.json"
        is_latest = latest_exists and (r.resolve() == LATEST_LINK.resolve())
        marker = " [LATEST]" if is_latest else ""

        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            print(f"\n{r.name}{marker}")
            print(f"  Strategy: {meta.get('strategy', 'N/A')}")
            print(f"  Created: {meta.get('created_at', 'N/A')}")
            perf = meta.get('performance', {})
            if perf:
                print(f"  Annual Return: {perf.get('annual_return', 0)*100:.2f}%")
                print(f"  Sharpe: {perf.get('sharpe', 0):.2f}")
        else:
            print(f"\n{r.name}{marker} (no metadata)")

    return 0


def _show_experiment(args):
    """显示实验详情"""
    run_dir = None

    if args.run_id:
        run_dir = EXPERIMENT_STORE / args.run_id
    elif LATEST_LINK.exists():
        run_dir = LATEST_LINK
    else:
        print("No experiment found.")
        return 1

    if not run_dir.exists():
        print(f"Experiment not found: {run_dir}")
        return 1

    print(f"\n{'='*60}")
    print(f"  Experiment: {run_dir.name}")
    print(f"{'='*60}")

    # 读取配置
    config_path = run_dir / "config.json"
    if config_path.exists():
        config = json.loads(config_path.read_text(encoding="utf-8"))
        print("\nConfiguration:")
        for k, v in config.items():
            if k != 'func':
                print(f"  {k}: {v}")

    # 读取元数据
    meta_path = run_dir / "metadata.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        print("\nMetadata:")
        for k, v in meta.items():
            if k not in ('performance', 'results'):
                print(f"  {k}: {v}")

        perf = meta.get('performance', {})
        if perf:
            print("\nPerformance:")
            for k, v in perf.items():
                if isinstance(v, float):
                    if k in ('annual_return', 'max_drawdown'):
                        print(f"  {k}: {v*100:.2f}%")
                    else:
                        print(f"  {k}: {v:.4f}")
                else:
                    print(f"  {k}: {v}")

    # 显示报告路径
    report_path = meta.get('report_path') if meta_path.exists() else None
    if report_path and Path(report_path).exists():
        print(f"\nReport: {report_path}")

    return 0


def _replay_experiment(args):
    """回放历史实验"""
    if not args.run_id:
        print("Error: --run-id required for replay")
        return 1

    run_dir = EXPERIMENT_STORE / args.run_id
    if not run_dir.exists():
        print(f"Experiment not found: {run_dir}")
        return 1

    print(f"Replaying experiment: {args.run_id}")

    # 读取配置
    config_path = run_dir / "config.json"
    if not config_path.exists():
        print("No config found for replay")
        return 1

    config = json.loads(config_path.read_text(encoding="utf-8"))

    # 创建新的实验目录（基于历史配置）
    EXPERIMENT_STORE.mkdir(exist_ok=True, parents=True)
    new_exp_dir = _new_experiment_dir()

    print(f"New experiment directory: {new_exp_dir}")

    # 复制原始配置（标记为 replay）
    config['replay_of'] = args.run_id
    _save_experiment_config(new_exp_dir, config)

    print("\nReplaying with configuration from:", args.run_id)
    print("Note: Full replay requires original data and models to be available.")

    # TODO: 实现完整的实验回放逻辑
    # - 重新执行数据加载、因子准备、模型预测、策略生成、回测

    return 0


# ============================================================================
# CLI 入口
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="量化实验编排",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m cli.experiment run --strategy weekly_top5
  python -m cli.experiment run --strategy weekly_top5 --model lgbm_regression
  python -m cli.experiment list
  python -m cli.experiment show --run-id run_20260418_120000
  python -m cli.experiment latest
  python -m cli.experiment replay --run-id run_20260418_120000
        """,
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # run
    p_run = sub.add_parser("run", help="运行实验")
    p_run.add_argument("--strategy", default="weekly_top5",
                       choices=["weekly_top5", "weekly_top20"])
    p_run.add_argument("--factor-set", default="latest",
                       choices=["latest", "alpha158", "alpha158_plus_custom"])
    p_run.add_argument("--model", default="lgbm_regression",
                       choices=["lgbm_regression", "lgbm_ranking"])
    p_run.add_argument("--market", default="csi300")
    p_run.add_argument("--train-start", default="2021-01-01")
    p_run.add_argument("--train-end", default="2024-12-31")
    p_run.add_argument("--backtest-start", default="2023-01-01")
    p_run.add_argument("--backtest-end", default="2024-12-31")
    p_run.add_argument("--initial-capital", type=float, default=10_000_000)
    p_run.set_defaults(func=_run_experiment)

    # list
    p_list = sub.add_parser("list", help="列出所有实验")
    p_list.set_defaults(func=_list_experiments)

    # show
    p_show = sub.add_parser("show", help="显示实验详情")
    p_show.add_argument("--run-id", help="实验 ID")
    p_show.set_defaults(func=_show_experiment)

    # latest
    p_latest = sub.add_parser("latest", help="显示最新实验")
    p_latest.set_defaults(func=lambda args: _show_experiment(argparse.Namespace(run_id=None)))

    # replay
    p_replay = sub.add_parser("replay", help="回放历史实验")
    p_replay.add_argument("--run-id", required=True)
    p_replay.set_defaults(func=_replay_experiment)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())