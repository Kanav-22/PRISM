"""
twin/ - the PRISM digital twin (Phase G).

A synthetic SOURCE that emits genuine OROS .txt recordings into the watched twin
folder, so the FULL pipeline (physics -> model -> DSP -> fusion -> advisor ->
storage -> /ws) runs with no hardware. The diagnosis pipeline is source-agnostic;
the twin is just an alternate writer of the same OROS format the rig produces.

  twin.signals  - synthesize the channels (acc fault + severity, vel/dis/orbit)
  twin.writer   - write a genuine OROS .txt (latin-1, trailing tab, the format the
                  loader trusts by row-count)
  twin.engine   - TwinEngine: an in-server background thread that emits on a cadence

HARD RULE: synthetic data is DEMO / VALIDATION ONLY. It must never enter model
training (model.datamodule refuses any recording sourced from the twin folder).
"""
from twin.signals import CONDITIONS, VERDICT_BY_CONDITION, synth_acc, synth_channels
from twin.writer import write_oros
from twin.engine import TwinEngine

__all__ = [
    "CONDITIONS", "VERDICT_BY_CONDITION", "synth_acc", "synth_channels",
    "write_oros", "TwinEngine",
]
