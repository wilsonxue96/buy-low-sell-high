"""
Unified Model Artifact Format

Provides a standardized format for saving and loading trained models with metadata.
Ensures backward compatibility with legacy bare model pickle files.

Exports:
    - ModelArtifact: Dataclass for model artifact with metadata
    - save_artifact: Save model artifact to file
    - load_artifact: Load and validate model artifact from file
    - load_model_compat: Backward compatible model loading
    - artifact_to_dict: Convert artifact to dict (excludes model object)
"""

import os
import pickle
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Dict, Optional, Tuple


# Required fields for validation
REQUIRED_FIELDS = [
    "model_name",
    "task_type",
    "market",
    "label_expr",
    "eval_metric",
    "created_at",
    "version",
]


@dataclass
class ModelArtifact:
    """
    Standardized model artifact with metadata.
    
    Attributes:
    -----------
    model : Any
        The trained model object
    model_name : str
        Name of the model (e.g., "LGBM", "XGB", "CatBoost")
    task_type : str
        Type of task - "single_stock" or "cross_sectional"
    market : str
        Market pool used (e.g., "csi300", "all")
    label_expr : str
        Label expression used for training
    eval_metric : str
        Evaluation metric used (e.g., "ic", "rank_ic", "mse")
    eval_score : float | None
        Evaluation score on validation set
    train_start : str
        Training start date (YYYY-MM-DD)
    train_end : str
        Training end date (YYYY-MM-DD)
    valid_start : str
        Validation start date (YYYY-MM-DD)
    valid_end : str
        Validation end date (YYYY-MM-DD)
    test_start : str
        Test start date (YYYY-MM-DD)
    test_end : str
        Test end date (YYYY-MM-DD)
    feature_names : list[str] | None
        List of feature names used (optional)
    created_at : str
        Creation timestamp in ISO format
    version : str
        Artifact format version (default "3.0")
    metadata : dict
        Extra custom metadata
    """
    model: Any
    model_name: str
    task_type: str
    market: str
    label_expr: str
    eval_metric: str
    eval_score: Optional[float] = None
    train_start: str = ""
    train_end: str = ""
    valid_start: str = ""
    valid_end: str = ""
    test_start: str = ""
    test_end: str = ""
    feature_names: Optional[list[str]] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    version: str = "3.0"
    metadata: Dict[str, Any] = field(default_factory=dict)
    model_run_id: Optional[str] = None


def save_artifact(artifact: ModelArtifact, path: str) -> None:
    """
    Save model artifact to file with pickle.
    
    Creates parent directories if they don't exist.
    
    Parameters:
    -----------
    artifact : ModelArtifact
        The model artifact to save
    path : str
        File path to save to
    """
    # Create parent directories if needed
    parent_dir = os.path.dirname(path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    
    with open(path, "wb") as f:
        pickle.dump(artifact, f)


def load_artifact(path: str) -> ModelArtifact:
    """
    Load and validate model artifact from file.
    
    Parameters:
    -----------
    path : str
        File path to load from
        
    Returns:
    --------
    ModelArtifact: The loaded artifact
        
    Raises:
    -------
    FileNotFoundError: If file doesn't exist
    ValueError: If artifact is missing required fields
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Model artifact not found: {path}")
    
    with open(path, "rb") as f:
        artifact = pickle.load(f)
    
    if not isinstance(artifact, ModelArtifact):
        raise ValueError(f"Invalid artifact format: expected ModelArtifact, got {type(artifact)}")
    
    # Validate required fields
    artifact_dict = asdict(artifact)
    missing_fields = [f for f in REQUIRED_FIELDS if f not in artifact_dict or artifact_dict[f] is None or artifact_dict[f] == ""]
    
    if missing_fields:
        raise ValueError(f"Artifact missing required fields: {missing_fields}")
    
    return artifact


def load_model_compat(path: str) -> Tuple[Any, Optional[ModelArtifact]]:
    """
    Backward compatible model loading.
    
    Supports both new artifact format and legacy bare model pickle.
    
    Parameters:
    -----------
    path : str
        File path to load from
        
    Returns:
    --------
    Tuple[Any, Optional[ModelArtifact]]:
        - The model object
        - The artifact (if new format) or None (if legacy)
    """
    if not os.path.exists(path):
        return None, None
    
    with open(path, "rb") as f:
        artifact = pickle.load(f)
    
    # Check if it's the new artifact format
    if isinstance(artifact, ModelArtifact):
        return artifact.model, artifact
    
    # Check if it's a dict with "model" key (intermediate format)
    if isinstance(artifact, dict) and "model" in artifact:
        # Convert old dict format to ModelArtifact if possible
        try:
            model_name = artifact.get("model_name", "unknown")
            task_type = artifact.get("task_type", "unknown")
            market = artifact.get("market", "unknown")
            label_expr = artifact.get("label_expr", "unknown")
            eval_metric = artifact.get("eval_method", artifact.get("eval_metric", "unknown"))
            eval_score = artifact.get("eval_score")
            train_start = artifact.get("train_start", "")
            train_end = artifact.get("train_end", "")
            valid_start = artifact.get("valid_start", "")
            valid_end = artifact.get("valid_end", "")
            test_start = artifact.get("test_start", "")
            test_end = artifact.get("test_end", "")
            created_at = artifact.get("created_at", datetime.now().isoformat())
            
            new_artifact = ModelArtifact(
                model=artifact["model"],
                model_name=model_name,
                task_type=task_type,
                market=market,
                label_expr=label_expr,
                eval_metric=eval_metric,
                eval_score=eval_score,
                train_start=train_start,
                train_end=train_end,
                valid_start=valid_start,
                valid_end=valid_end,
                test_start=test_start,
                test_end=test_end,
                created_at=created_at,
                version="3.0",
                metadata={"converted_from_dict": True},
            )
            return artifact["model"], new_artifact
        except Exception:
            # If conversion fails, return as legacy
            return artifact.get("model"), None
    
    # Legacy bare model
    return artifact, None


def artifact_to_dict(artifact: ModelArtifact) -> Dict[str, Any]:
    """
    Convert artifact to dictionary for serialization.
    
    Excludes the model object itself.
    
    Parameters:
    -----------
    artifact : ModelArtifact
        The model artifact to convert
        
    Returns:
    --------
    dict: Dictionary representation (excludes model object)
    """
    result = asdict(artifact)
    # Remove the model object from dict
    result.pop("model", None)
    return result


__all__ = [
    "ModelArtifact",
    "save_artifact",
    "load_artifact",
    "load_model_compat",
    "artifact_to_dict",
]
