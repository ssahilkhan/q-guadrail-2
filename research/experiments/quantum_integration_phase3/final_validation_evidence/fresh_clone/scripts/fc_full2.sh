#!/bin/bash
SP=$(pwd -W); FC=$SP/fresh_clone; PYS=/d/Projects/Quantum/Q_Gaudrail_main_candidate/.venv/Scripts/python.exe
export PYEXE=$FC/venv_lite/Scripts/python.exe; $PYS run_full_suite.py "$FC/q-guardian" "$FC/suite_FULL_lite_final.txt" src
export PYEXE=$FC/venv_all/Scripts/python.exe; $PYS run_full_suite.py "$FC/q-guardian" "$FC/suite_FULL_all_final.txt" src
echo done > $FC/full2_done.txt
