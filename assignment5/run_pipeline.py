# -*- coding: utf-8 -*-
"""Requirements -> Modelling -> Design -> Coding (orchestrates SQL Server Agent)."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import INTER_AGENT_LOG, MESSAGES, OUTPUTS, log
from coding_agent.agent import CodingAgent
from design_agent.agent import DesignAgent
from modelling_agent.agent import ModellingAgent
from requirements_agent.agent import RequirementsAgent


def main() -> None:
    for d in (MESSAGES, OUTPUTS):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    INTER_AGENT_LOG.write_text("", encoding="utf-8")

    log("pipeline", "==== Assignment 5 run start: requirements -> modelling -> design -> coding ====")
    RequirementsAgent().run()
    ModellingAgent().run()
    DesignAgent().run()
    artifacts = CodingAgent().run()
    log("pipeline", "==== Assignment 5 run end ====")
    print("\nCoding outputs:")
    for k, v in artifacts.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
