#!/bin/bash
# Script to download Andrew Grant's official Ethereal tuning dataset

echo "Downloading Ethereal Tuning Dataset Part 1 (~10M positions)..."
curl -L -o ethereal_data_1.zip "https://archive.org/download/lichess-big3-resolved/lichess-big3-resolved.7z"

echo "Note: The file is hosted on archive.org. If this is the specific lichess-big3-resolved.7z dataset you linked, it contains millions of deeply resolved positions."
echo "You will need p7zip to extract it (sudo apt install p7zip-full)."
