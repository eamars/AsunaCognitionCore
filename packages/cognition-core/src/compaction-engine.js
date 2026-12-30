/** DSH's basic compaction engine as the profile installs it: the patched copy (tools/dsh-inline), whose kept tail is
 * counted in the model's own tokens. A preset row naming `@deepseek-ai/dsh-compaction-basic` loads the released copy,
 * since DSH's loader resolves an in-box package name from the installation first; this module is imported from the
 * profile, and its import resolves there, as her own engine's does (compaction.js). */
export * from '@deepseek-ai/dsh-compaction-basic';
export { default } from '@deepseek-ai/dsh-compaction-basic';
