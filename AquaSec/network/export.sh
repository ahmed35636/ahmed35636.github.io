#!/bin/sh
# Offline request extraction for the lab capture. Send stdout to a CSV file.
set -eu
test "$#" -eq 1 || { echo 'usage: sh network/export.sh capture.pcapng' >&2; exit 2; }
exec tshark -n -r "$1" -d tcp.port==1502,mbtcp \
  -Y 'tcp.dstport == 1502 && modbus.func_code && ip' \
  -T fields -E header=y -E separator=, -E quote=d \
  -e frame.time_epoch -e ip.src -e ip.dst -e tcp.dstport -e mbtcp.unit_id -e modbus.func_code
