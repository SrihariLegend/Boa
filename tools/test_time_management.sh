#!/bin/bash
rm -f logs/boa-probe-*.jsonl

echo -e "uci\nisready\nposition startpos\ngo wtime 10000 btime 10000 winc 100 binc 100\nquit" | ./target/release/boa

sleep 1
ls -la logs/
FILE=$(ls -1t logs/boa-probe-*.jsonl | head -n 1)

echo "Last log file: $FILE"
if [ -n "$FILE" ]; then
    grep '"ti"' $FILE | tail -n 10
fi
