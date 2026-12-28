// DSH services finish starting in an async init (Service.init) that ctx.plugin runs; a test that constructs one
// directly, to pass config accessors as the Host does, runs it here, as DSH's own test harnesses do.
import { Service } from '@deepseek-ai/cordis';
import SessionProjectionCache from '@deepseek-ai/dsh-session-projection-cache';

export async function start(service) {
  await service[Service.init]?.();
  return service;
}

/** DSH's system prompt reads its settings through accessors the Host's config resolution builds; a test that constructs
 * it directly passes DSH's defaults this way. */
export const systemPromptConfig = () => Object.fromEntries(Object.entries({ includeHarnessIdentity: true,
  includeRuntimeContext: true, personaPrefix: '', personaSuffix: '', toolOrder: undefined })
  .map(([key, value]) => [key, { get: () => value }]));

// `writeData` is the fork's (ICD SES-4), installed with her profile from the inline build; the released package the
// suite runs on lacks it. Here it is the fork's method in the released one's terms: the same rows, read from the data.
if (!SessionProjectionCache.prototype.writeData) {
  SessionProjectionCache.prototype.writeData = async function writeData(data) {
    if (this.ctx.sessions.get(data.header.id) !== undefined)
      throw new Error(`session projection cache: "${data.header.id}" is loaded; checkpoint the live Session with write()`);
    if (data.persistedEventCount !== undefined && data.persistedEventCount !== data.seq)
      throw new Error(`session projection cache: "${data.header.id}" holds events its stored log lacks; only stored events may be checkpointed`);
    await this.write({ id: data.header.id, header: data.header, inheritedEventCount: data.inheritedEventCount,
      readonlyView: () => data });
  };
}
