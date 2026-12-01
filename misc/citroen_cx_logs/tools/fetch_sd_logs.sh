#!/bin/bash
# Copy the logs on the ECU's SD card (re_*.teeth trigger logs, re_*.mlg, crash reports *fail*.txt) to DataLogs/teeth/ over
# USB, without pulling the card. Close TunerStudio and the rusEFI console first.
# Usage: tools/fetch_sd_logs.sh [--list]     --list also prints the card's size, free space and largest files
# It asks the ECU to hand the card to the laptop ("sdmode pc"), copies the files that are not
# here yet, unmounts, and gives the card back to the ECU for logging ("sdmode auto").
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(cd "$HERE/.." && pwd)/DataLogs/teeth"
mkdir -p "$OUT"

ecu() { python3 "$HERE/ecu_text.py" --cmd "$1" 2>&1; }
# The drive showing up below is the check that the ECU handed the card over
ecu "sdmode pc" >/dev/null

PART=""
for _ in $(seq 1 15); do
    DISK=$(lsblk -dn -o NAME,SIZE,VENDOR,MODEL | awk '$3=="rusEFI" && $4=="SD" && $2!="0B"{print $1}' | head -1)
    [ -n "$DISK" ] && PART=$(lsblk -ln -o NAME,FSTYPE "/dev/$DISK" | awk '$2=="vfat"{print $1}' | head -1)
    [ -n "$PART" ] && break
    sleep 1
done
if [ -z "$PART" ]; then
    echo "The ECU's card did not show up on the laptop (TunerStudio closed? card in?)"; ecu "sdmode auto" >/dev/null; exit 1
fi

MP=$(lsblk -ln -o MOUNTPOINT "/dev/$PART" | head -1)
if [ -z "$MP" ]; then
    udisksctl mount -b "/dev/$PART" >/dev/null || true
    MP=$(lsblk -ln -o MOUNTPOINT "/dev/$PART" | head -1)
fi
if [ -z "$MP" ]; then
    echo "Could not mount /dev/$PART"; ecu "sdmode auto" >/dev/null; exit 1
fi

NEW=0
shopt -s nullglob
for f in "$MP"/re_*.teeth "$MP"/re_*.mlg "$MP"/*fail*.txt; do
    b=$(basename "$f")
    [ -e "$OUT/bench_simulated_$b" ] && continue
    # Is local file $1 this card file? A local .teeth copy holds only the log's real content (the
    # card file may be the 32 MB the firmware reserves), so compare that much of the card file.
    same_as() {
        local n; n=$(stat -c %s "$1")
        case "$b" in
            *.teeth) if [ "$n" -gt 0 ]; then cmp -s -n "$n" "$f" "$1"; else [ "$(stat -c %s "$f")" -eq 0 ]; fi ;;
            *) cmp -s "$f" "$1" ;;
        esac
    }
    d="$b"
    if [ -e "$OUT/$b" ]; then
        # Same name already here. The ECU reuses names (crash reports are numbered by power cycle
        # count, which restarts after a flash; the log counter restarts on a fresh card), so
        # compare contents and keep a different file under a dated name instead of skipping it.
        same_as "$OUT/$b" && continue
        dup=""; for o in "$OUT"/*__"$b"; do same_as "$o" && dup=1; done
        [ -n "$dup" ] && continue
        d="$(date +%Y-%m-%d_%H%M)__$b"
    fi
    case "$b" in
        *.teeth) python3 "$HERE/teeth_trim.py" --copy "$f" "$OUT/$d" ;;
        *) cp -p "$f" "$OUT/$d" ;;
    esac && { NEW=$((NEW + 1)); printf "  copied %-34s %9d bytes\n" "$d" "$(stat -c %s "$OUT/$d")"; }
done
echo "$NEW new file(s) in $OUT; $(ls "$MP"/re_*.teeth "$MP"/re_*.mlg 2>/dev/null | wc -l) log file(s) on the card, $(df -h --output=avail "$MP" | tail -1 | tr -d ' ') free"

if [ "${1:-}" = "--list" ]; then      # what is on the card and how much room is left
    df -h --output=size,used,avail,pcent "$MP" | sed 's/^/  /'
    echo "  largest files:"; ls -lS --time-style=+%Y-%m-%d "$MP" | awk 'NR>1{printf "    %11d  %s  %s\n",$5,$6,$7}' | head -12
    echo "  $(ls -A "$MP" | wc -l) entries; our logs (.teeth, .mlg, fail reports) $(find "$MP" -maxdepth 1 \( -name 're_*' -o -name '*fail*.txt' \) -printf '%s\n' | awk '{s+=$1} END{printf "%.1f MB", s/1e6}'), everything else $(find "$MP" -type f ! -name 're_*' ! -name '*fail*.txt' -printf '%s\n' | awk '{s+=$1} END{printf "%.0f MB", s/1e6}')"
fi

sync
udisksctl unmount -b "/dev/$PART" >/dev/null || echo "WARNING: could not unmount /dev/$PART"
ecu "sdmode auto" >/dev/null
sleep 2
if ecu sdinfo | grep "SD enabled" | grep -q "status=MOUNTED"; then
    echo "Card is back with the ECU for logging"
else
    echo "WARNING: the ECU does not report the card mounted for logging; check with: python3 tools/ecu_text.py --cmd sdinfo"
fi
