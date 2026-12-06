#!/bin/bash
SP=$(pwd -W); FC=$SP/fresh_clone; PYS=/d/Projects/Quantum/Q_Gaudrail_main_candidate/.venv/Scripts/python.exe
while ! grep -q "^EXIT" fresh_clone/suite_lite.txt 2>/dev/null; do sleep 5; done
export PYEXE=$FC/venv_all/Scripts/python.exe
$PYS run_oa_suite.py "$FC/q-guardian" "$FC/suite_all.txt" src
$PYS clone_check_final.py "$FC/q-guardian" "$FC/venv_lite/Scripts/python.exe" fclite 8781 27241 > fresh_clone/app_lite.log 2>&1
$PYS clone_check_final.py "$FC/q-guardian" "$FC/venv_all/Scripts/python.exe" fcall 8782 27242 > fresh_clone/app_all.log 2>&1
echo CHAINDONE > fresh_clone/chain_done.txt
