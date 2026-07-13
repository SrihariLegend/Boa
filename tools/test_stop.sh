#!/bin/bash
(
    echo "position startpos"
    echo "go infinite"
    sleep 1
    echo "stop"
    sleep 1
    echo "quit"
) | cargo run --release -q > test_stop.log
