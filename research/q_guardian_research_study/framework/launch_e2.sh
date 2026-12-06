#!/bin/bash
cd /d/Projects/Quantum/Q_Gaudrail_research
for s in 20261205 20261206 20261207 20261208 20261209; do
  ./envs/py313/Scripts/python.exe -I framework/exp02_score.py $s > logs/e2_$s.txt 2>&1 &
done
wait
echo ALL_DONE
