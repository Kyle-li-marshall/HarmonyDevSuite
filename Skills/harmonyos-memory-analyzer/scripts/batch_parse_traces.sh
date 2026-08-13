#!/bin/bash
# Batch parse all htrace files in a directory
# Each file gets parsed into its own output directory

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# 检测操作系统并选择对应平台的 trace_streamer
OS_TYPE="$(uname -s)"
case "$OS_TYPE" in
    Darwin*)
        TRACE_STREAMER="$SCRIPT_DIR/../tools/mac/trace_streamer"
        ;;
    Linux*)
        TRACE_STREAMER="$SCRIPT_DIR/../tools/linux/trace_streamer"
        ;;
    MINGW*|MSYS*|CYGWIN*)
        TRACE_STREAMER="$SCRIPT_DIR/../tools/windows/trace_streamer.exe"
        ;;
    *)
        echo "Error: unsupported OS $OS_TYPE"
        exit 1
        ;;
esac

if [ ! -f "$TRACE_STREAMER" ]; then
    echo "Error: trace_streamer not found at $TRACE_STREAMER"
    exit 1
fi

INPUT_DIR="$1"
if [ -z "$INPUT_DIR" ]; then
    echo "Usage: $0 <input_directory>"
    exit 1
fi

# Create output directory for parsed databases
OUTPUT_DIR="$INPUT_DIR/parsed_dbs"
mkdir -p "$OUTPUT_DIR"

# Find all htrace files
HTRACE_FILES=$(find "$INPUT_DIR" -maxdepth 1 -name "*.htrace" -type f | sort)

if [ -z "$HTRACE_FILES" ]; then
    echo "No htrace files found in $INPUT_DIR"
    exit 1
fi

echo "Found htrace files:"
echo "$HTRACE_FILES"
echo ""

# Parse each file
COUNT=0
for HTRACE in $HTRACE_FILES; do
    BASENAME=$(basename "$HTRACE" .htrace)
    WORK_DIR="$OUTPUT_DIR/work_$BASENAME"

    echo "Parsing: $BASENAME"

    # Create isolated work directory
    mkdir -p "$WORK_DIR"

    # Copy htrace to work directory
    cp "$HTRACE" "$WORK_DIR/hiprofiler_data.htrace"

    # Run trace_streamer in work directory with -e option
    cd "$WORK_DIR"
    "$TRACE_STREAMER" hiprofiler_data.htrace -e "${BASENAME}.db" 2>&1 | head -5

    # Check for output database
    if [ -f "${BASENAME}.db" ]; then
        mv "${BASENAME}.db" "$OUTPUT_DIR/${BASENAME}.db"
        SIZE=$(ls -lh "$OUTPUT_DIR/${BASENAME}.db" | awk '{print $5}')
        echo "  -> Created ${BASENAME}.db ($SIZE)"
        COUNT=$((COUNT + 1))
    else
        echo "  -> ERROR: ${BASENAME}.db not created"
    fi

    # Cleanup work directory
    cd "$OUTPUT_DIR"
    rm -rf "$WORK_DIR"

    echo ""
done

echo "========================================"
echo "Parsed $COUNT trace files"
echo "Output directory: $OUTPUT_DIR"
ls -lh "$OUTPUT_DIR"/*.db 2>/dev/null || echo "No db files created"