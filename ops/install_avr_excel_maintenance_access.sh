#!/usr/bin/env bash
set -euo pipefail

test "$(id -u)" -eq 0
id avrexcel >/dev/null
id maxbot >/dev/null
id maxdeploy >/dev/null
test -f /root/avr-excel-maint.stage
test -f /root/avrexcel.sudoers.stage
visudo -cf /root/avrexcel.sudoers.stage

install -d -o maxdeploy -g maxdeploy -m 755 /opt/vladislaw/excel-maintenance
install -o root -g root -m 755 /root/avr-excel-maint.stage /usr/local/sbin/avr-excel-maint
install -o root -g root -m 440 /root/avrexcel.sudoers.stage /etc/sudoers.d/avrexcel-maint
visudo -cf /etc/sudoers.d/avrexcel-maint

# File replacement by maxbot drops ACLs, so remove the earlier direct-access
# experiment. Future operations must go through the audited maxbot command.
setfacl -x u:avrexcel /opt/vladislaw/data
setfacl -x u:avrexcel,d:u:avrexcel /opt/vladislaw/data/excel
if test -d /opt/vladislaw/data/excel/backups; then
    setfacl -x u:avrexcel,d:u:avrexcel /opt/vladislaw/data/excel/backups
fi
find /opt/vladislaw/data/excel -maxdepth 1 -type f -name '*.xlsx' -exec sh -c 'for f do setfacl -x u:avrexcel "$f" 2>/dev/null || true; done' sh {} +

rm -f /root/avr-excel-maint.stage /root/avrexcel.sudoers.stage
echo AVREXCEL_RESTRICTED_HELPER_INSTALLED
