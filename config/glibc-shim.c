/* HackMate-Live — compatibility shim for glibc programs run on Alpine (musl).
 *
 * Stambha's Linux tool is built for glibc.  With Alpine's gcompat it loads,
 * except for one symbol gcompat does not provide: __res_init(), which the
 * Rust standard library calls to make glibc read /etc/resolv.conf again
 * after a failed name lookup.  musl reads that file at every lookup, so
 * there is nothing to do.
 *
 * Built by scripts/03-configure-autostart.sh with -nostdlib (no libc needed)
 * and loaded with LD_PRELOAD by /usr/local/bin/hml-run-stambha only.
 */
int __res_init(void)
{
	return 0;
}
