#!/bin/bash
SP=$(pwd); PYS=/d/Projects/Quantum/Q_Gaudrail_main_candidate/.venv/Scripts/python.exe
export PYEXE="$SP/published_clone/venv/Scripts/python.exe"
$PYS run_oa_suite.py "$SP/release_sim4" "$SP/oa_suite_sim4_lite.txt" src
export PYEXE="$SP/venv_all/Scripts/python.exe"
$PYS run_oa_suite.py "$SP/release_sim4" "$SP/oa_suite_sim4_all.txt" src
