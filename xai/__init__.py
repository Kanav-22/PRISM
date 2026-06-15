"""
xai package - prove the model agrees with physics (Phase 4).

  attribution        frequency-band occlusion: which frequencies drove the model
  shap_analysis      SHAP over frequency-band features
  counterfactual     minimal change that flips the window to 'healthy'
  physics_agreement  overlay model-important freqs on theoretical fault lines ->
                     explicit MODEL-AGREES-WITH-PHYSICS check (headline credibility)

Lazy re-exports (PEP 562) so `python -m xai.<module>` does not double-import.
"""
from importlib import import_module

_EXPORTS = {
    "load_model": "attribution", "frequency_importance": "attribution",
    "top_frequencies": "attribution", "normalize_window": "attribution",
    "predict_probs": "attribution",
    "frequency_shap": "shap_analysis", "explain_shap": "shap_analysis",
    "counterfactual": "counterfactual",
    "physics_agreement": "physics_agreement", "check_agreement": "physics_agreement",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name in _EXPORTS:
        return getattr(import_module(f"{__name__}.{_EXPORTS[name]}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(__all__)
