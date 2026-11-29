// A context the worker built, drawn in the intake as the plugin draws a turn's first notice (index.js `message`:
// intakeContext, composeContext on an empty surface, renderIntake). stdin {context, scene_kind}; stdout {notice, lines,
// unknown}. tests/test_intake.py runs it so a test drives the real producer's output through the real render.
import { composeContext, visibleCarried } from '../packages/cognition-core/src/context-delivery.js';
import { ALWAYS_INTAKE, HANDLES_INTAKE, INTAKE_VERSION, intakeContext, linesText, renderIntake }
  from '../packages/cognition-core/src/intake.js';

let input = '';
for await (const chunk of process.stdin) input += chunk;
const { context, scene_kind: sceneKind } = JSON.parse(input);
const inner = intakeContext(context, { sceneKind });
const composed = composeContext(inner, visibleCarried({ surface: { nodes: [] } }), undefined,
  { version: INTAKE_VERSION, always: ALWAYS_INTAKE, handles: HANDLES_INTAKE });
const drawn = renderIntake(composed, { full: inner });
process.stdout.write(JSON.stringify({ notice: drawn.notice, lines: linesText(drawn.rows), unknown: drawn.unknown }));
