# AV Rescue: Excel maintenance access and December 2026 change

The live workbooks on IHC are under `/opt/vladislaw/data/excel`:

- `evacuation.xlsx` is the driver salary workbook. Its December sheet keeps the unadjusted amounts reported by drivers.
- `payroll.xlsx` is the general transport register. From 2026-12-01 onward, amount cells are written as `=ROUND(original_amount*105/100,2)`.

On 2026-12-01, the owner confirmed that December salary columns F, I, J, L, N, Q, R, and T represented inactive drivers or an empty column. They had no December earnings. The operation backed up the workbook and removed those columns. During a failed deployment and automatic rollback, the old startup code recreated three empty columns (Bodrov, Shchurikhin, Akimenko). They were removed again after the corrected release started. A comparison against the original backup verified all 33,691 retained nonempty cells across eight sheets. Historical months were not changed.

The seven existing December transport-register rows received the 5% formula after a separate backup. The MAX writer in release `9642648b0eaf101878ae5584aee80e6467c787d2` applies the same rule to future rows; it leaves salary amounts unchanged. The active service and `/health` were checked after deployment. There was no synthetic production MAX message sent.

## Access without asking for the root password again

- Windows SSH private key: `C:\Users\vla-l\.ssh\avr_excel_maintenance_20261201_ed25519`. Keep it outside Git; do not paste it into chat.
- Server login: `avrexcel@130.49.173.150`. This user cannot read Excel files directly and has no root sudo. It can invoke `/usr/local/sbin/avr-excel-maint <reviewed-script-basename>` as `maxbot`.
- A script must be placed in `/opt/vladislaw/excel-maintenance` by the separate `maxdeploy` account and be owned by `maxdeploy` with mode `0644`. The helper and sudoers entry are root-owned. Verify any new script before uploading or running it.
- Read-only example: `ssh -o BatchMode=yes -i C:\Users\vla-l\.ssh\avr_excel_maintenance_20261201_ed25519 avrexcel@130.49.173.150 'sudo -n -u maxbot /usr/local/sbin/avr-excel-maint probe'`.
- The IHC root password was separately saved in Windows DPAPI at `C:\Users\vla-l\AppData\Local\AVRescue\Credentials\ihc-root-130.49.173.150.xml` with protected ACLs. This is bound to the current Windows user profile, not a cross-device backup. Never print it, commit it, or send it to chat.

For future edits: inspect the exact active workbook and sheet, make a checksum-verified backup, apply only the requested change under the workbook lock, compare retained values with the backup, and check `max-webhook` health. Do not restart MAX for an Excel-only edit. Avoid hard-coded employee bootstrapping: it recreates retired columns.

## Deployment incident and permanent fix

The safe deployer passed 78 tests but initially switched to a release directory with mode `0700`, which `maxbot` could not enter. Its rollback restored the previous healthy release. After giving the tested new release mode `0755`, the service started and passed `/health`. The installed `/usr/local/bin/avr-max-deploy` was then updated with `chmod 0755 "$staging"` before activation. Its previous binary was preserved as `/usr/local/bin/avr-max-deploy.before-20261201`. The same source fix is in commit `029705f` on branch `fix/report-five-percent-payroll-20261201`.

The deployment gate requires a complete validated Excel backup no older than 72 hours. The current verified set was created at `/opt/vladislaw/data/excel/backups/20261201T094949Z`. Create a fresh set for later deployments; do not weaken the age check.
