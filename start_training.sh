#!/bin/bash

LOGFILE="/home/eizen-ait/prasad/training_results/train.log"
mkdir -p /home/eizen-ait/prasad/training_results

if [ "$1" == "--resume" ]; then
    echo "Resuming training... logs → $LOGFILE"
    nohup /home/eizen-ait/prasad/venv/bin/python3 /home/eizen-ait/prasad/train.py --resume \
        >> "$LOGFILE" 2>&1 &
else
    echo "Starting fresh training... logs → $LOGFILE"
    nohup /home/eizen-ait/prasad/venv/bin/python3 /home/eizen-ait/prasad/train.py \
        >> "$LOGFILE" 2>&1 &
fi

echo "PID: $!"
echo $! > /home/eizen-ait/prasad/training_results/train.pid
echo "Run: tail -f $LOGFILE  to watch progress"
