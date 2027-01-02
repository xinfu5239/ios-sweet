#!/system/bin/sh
# Copies iOS from internal storage (only read) to partition 2 of the SD card.
# Runs in OrangeFox. Stops before writing if anything does not look as expected.
SRC=${SRC:-/dev/block/by-name/userdata}
SYS=${SYS:-/sys/class/block}
DEV=${DEV:-/dev/block}
START=192940032      # first sector of the card's iOS partition
SIZE=43520000        # its size in sectors
M=1048576
CHUNKS=${CHUNKS:-64} # of 256 MiB = 16 GiB
MB=${MB:-256}

die() { echo "STOPPED: $1"; echo "RESULT: FAILED"; exit 1; }
sig() { dd if="$1" bs=1 skip=1024 count=2 2>/dev/null; }
be32() { # big-endian number at byte $2
	set -- $(dd if="$1" bs=1 skip="$2" count=4 2>/dev/null | od -An -tu1)
	echo $(( ($1 << 24) | ($2 << 16) | ($3 << 8) | $4 ))
}

[ -e "$SRC" ] || die "no userdata partition found"
DST=
for d in "$SYS"/mmcblk*p2; do
	[ -e "$d/start" ] || continue
	if [ "$(cat "$d/start")" = "$START" ] && [ "$(cat "$d/size")" = "$SIZE" ]; then
		[ -z "$DST" ] || die "found two matching cards"
		DST="$DEV/$(basename "$d")"
	fi
done
[ -n "$DST" ] || die "the SD card's iOS partition was not found"
[ -e "$DST" ] || die "$DST does not exist"
grep -q "^$DST " /proc/mounts && die "$DST is mounted"
case "$(sig "$SRC")" in
	HX|H+) ;;
	*) die "internal storage does not hold an iOS volume" ;;
esac
# in MiB: Android's shell calculates with 32 bits
VOL=$(( ($(be32 "$SRC" 1064) / 1024) * ($(be32 "$SRC" 1068) / 1024) ))
echo "iOS volume: $VOL MiB"
[ "$VOL" -gt 0 ] && [ "$VOL" -le $(( CHUNKS * MB )) ] || die "unexpected iOS volume size"
echo "from: $SRC (only read)"
echo "to:   $DST"

i=0
while [ $i -lt $CHUNKS ]; do
	dd if="$SRC" of="$DST" bs=$M skip=$(( i * MB )) seek=$(( i * MB )) count=$MB conv=notrunc,fsync 2>/tmp/dd.err ||
		{ cat /tmp/dd.err; die "copy error in part $(( i + 1 ))"; }
	i=$(( i + 1 ))
	echo "copied $i of $CHUNKS"
done
sync
echo 3 > /proc/sys/vm/drop_caches 2>/dev/null

echo "checking the copy"
i=0; bad=0
while [ $i -lt $CHUNKS ]; do
	a=$(dd if="$SRC" bs=$M skip=$(( i * MB )) count=$MB 2>/dev/null | sha256sum)
	b=$(dd if="$DST" bs=$M skip=$(( i * MB )) count=$MB 2>/dev/null | sha256sum)
	i=$(( i + 1 ))
	if [ -n "$a" ] && [ "$a" = "$b" ]; then echo "checked $i of $CHUNKS"; else echo "part $i DIFFERS"; bad=$(( bad + 1 )); fi
done
[ $bad = 0 ] || die "$bad parts differ"
echo "RESULT: OK, iOS is on the card"
