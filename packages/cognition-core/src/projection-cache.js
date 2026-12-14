/** DSH's session projection cache as the profile installs it: the patched copy (tools/dsh-inline), which has
 * `writeData` (ICD SES-4). DSH's loader resolves an in-box package name from the installation first, so a row naming
 * `@deepseek-ai/dsh-session-projection-cache` loads the released copy; this module is imported from the profile, and
 * its import resolves there, as the compaction engine's does. */
export * from '@deepseek-ai/dsh-session-projection-cache';
export { default } from '@deepseek-ai/dsh-session-projection-cache';
