#!/bin/bash
# usage: queue.sh SHARD  -- runs the revision-4 experiments for one of two shards in sequence
S=$1; R=../results_v4
for E in budget delta cgf seeds inst2; do
  python3 run4.py $E $S 2 $R/${E}_$S.csv >> $R/log_${E}_$S.txt 2>&1
done
echo DONE >> $R/queue_$S.txt
