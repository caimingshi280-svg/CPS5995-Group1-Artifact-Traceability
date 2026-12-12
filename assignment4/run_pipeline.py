# -*- coding: utf-8 -*-
"""One-click pipeline: Requirements Agent -> Modelling Agent -> Design Agent, all through the channel."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import INTER_AGENT_LOG, MESSAGES, OUTPUTS, log
from design_agent.agent import DesignAgent
from modelling_agent.agent import ModellingAgent
from requirements_agent.agent import RequirementsAgent


def main() -> None:
    for d in (MESSAGES, OUTPUTS):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    INTER_AGENT_LOG.write_text("", encoding="utf-8")

    log("pipeline", "==== Assignment 4 run start: requirements -> modelling -> design ====")
    RequirementsAgent().run()
    ModellingAgent().run()
    artifacts = DesignAgent().run()
    log("pipeline", "==== Assignment 4 run end ====")
    print("\nDesign outputs:")
    for k, v in artifacts.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
