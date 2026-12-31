import { fail, redirect } from '@sveltejs/kit';
import {
  getDealPipelines,
  createPipeline,
  renamePipeline,
  deletePipeline,
  createStage,
  updateStage,
  deleteStage,
  moveStage,
  type StageValues
} from '#lib/server/v2/deal-pipelines.js';
import { readableError } from '#lib/server/v2/form-errors.js';
import { apiStatus } from '#lib/api-errors.js';
import type { Actions, PageServerLoad } from './$types';

const ADMIN_ONLY = 'Only an admin can change deal pipelines.';
const KINDS = ['open', 'won', 'lost'];
const DAYS = /^\d{1,4}$/;

/** `?pipeline=<id>` picks whose stages are shown; see `getDealPipelines`. */
export const load: PageServerLoad = async ({ cookies, url }) => {
  return getDealPipelines({ cookies }, url.searchParams.get('pipeline'));
};

/** The steps the form holds, blank ones dropped, or null when it had none to show. */
function readSteps(form: FormData): StageValues['steps'] {
  const text = form.get('steps')?.toString();
  if (text === undefined) return null;
  try {
    const parsed: unknown = JSON.parse(text);
    if (!Array.isArray(parsed)) return null;
    const rows = parsed as ({ id?: unknown; label?: unknown } | null)[];
    return rows
      .map((row) => ({ id: String(row?.id ?? ''), label: String(row?.label ?? '').trim() }))
      .filter((row) => row.label);
  } catch {
    return null;
  }
}

function readStage(form: FormData): StageValues {
  return {
    label: form.get('label')?.toString().trim() ?? '',
    kind: form.get('kind')?.toString() ?? 'open',
    expectedDays: form.get('expected_days')?.toString().trim() ?? '',
    warningDays: form.get('warning_days')?.toString().trim() ?? '',
    steps: readSteps(form)
  };
}

/**
 * The form's own checks, a UX hint: the serializer applies the same rules and
 * is what decides.
 */
function stageProblem(values: ReturnType<typeof readStage>): string | null {
  if (!values.label) return 'Give the stage a name.';
  if (!KINDS.includes(values.kind)) return 'Pick open, won or lost.';
  for (const days of [values.expectedDays, values.warningDays]) {
    if (days !== '' && (!DAYS.test(days) || Number(days) < 1 || Number(days) > 3650)) {
      return 'Days are a whole number from 1 to 3650, or blank.';
    }
  }
  const labels = (values.steps ?? []).map((s) => s.label.toLowerCase());
  if (new Set(labels).size !== labels.length) return 'Two steps have the same name.';
  return null;
}

/**
 * Run one write and turn its refusal into a sentence under `key`. Every write
 * here is admin-only in `opportunity/views/pipeline_views.py`; `can_edit` only
 * hides the controls, so a 403 is still answered with a sentence rather than
 * the raw backend string.
 */
async function attempt(key: string, fallback: string, write: () => Promise<unknown>) {
  try {
    await write();
  } catch (err) {
    if (apiStatus(err) === 403) return fail(403, { [key]: { error: ADMIN_ONLY } });
    return fail(400, { [key]: { error: readableError(err, fallback) } });
  }
  return null;
}

export const actions: Actions = {
  async createPipeline(event) {
    const form = await event.request.formData();
    const name = form.get('name')?.toString().trim() ?? '';
    if (!name) return fail(400, { createPipeline: { error: 'Give the pipeline a name.' } });
    let createdId = '';
    const refused = await attempt('createPipeline', 'Could not create the pipeline.', async () => {
      createdId = (await createPipeline(event, { name })).id;
    });
    if (refused) return refused;
    // Straight to the new pipeline, so its seeded stages are what is on screen.
    redirect(303, `/settings/deal-pipelines?pipeline=${encodeURIComponent(createdId)}`);
  },

  async renamePipeline(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    const name = form.get('name')?.toString().trim() ?? '';
    if (!id || !name) return fail(400, { renamePipeline: { error: 'Give the pipeline a name.' } });
    return (
      (await attempt('renamePipeline', 'Could not rename the pipeline.', () =>
        renamePipeline(event, id, { name })
      )) ?? { renamed: true }
    );
  },

  async deletePipeline(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    if (!id)
      return fail(400, { deletePipeline: { error: 'That pipeline could not be identified.' } });
    const refused = await attempt('deletePipeline', 'Could not delete the pipeline.', () =>
      deletePipeline(event, id)
    );
    if (refused) return refused;
    // Its `?pipeline=` id is gone now, so land on the default without it.
    redirect(303, '/settings/deal-pipelines');
  },

  async createStage(event) {
    const form = await event.request.formData();
    const pipelineId = form.get('pipeline_id')?.toString() ?? '';
    const values = readStage(form);
    const problem = pipelineId ? stageProblem(values) : 'That pipeline could not be identified.';
    if (problem) return fail(400, { stage: { error: problem } });
    return (
      (await attempt('stage', 'Could not add the stage.', () =>
        createStage(event, pipelineId, values)
      )) ?? { saved: true }
    );
  },

  async updateStage(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    const values = readStage(form);
    const problem = id ? stageProblem(values) : 'That stage could not be identified.';
    if (problem) return fail(400, { stage: { error: problem } });
    return (
      (await attempt('stage', 'Could not save the stage.', () =>
        updateStage(event, id, values)
      )) ?? {
        saved: true
      }
    );
  },

  async deleteStage(event) {
    const form = await event.request.formData();
    const id = form.get('id')?.toString() ?? '';
    if (!id) return fail(400, { stageList: { error: 'That stage could not be identified.' } });
    return (
      (await attempt('stageList', 'Could not delete the stage.', () => deleteStage(event, id))) ?? {
        deleted: true
      }
    );
  },

  async moveStage(event) {
    const form = await event.request.formData();
    const pipelineId = form.get('pipeline_id')?.toString() ?? '';
    const id = form.get('id')?.toString() ?? '';
    const direction = form.get('direction')?.toString();
    if (!pipelineId || !id || (direction !== 'up' && direction !== 'down')) {
      return fail(400, { stageList: { error: 'That stage could not be moved.' } });
    }
    return (
      (await attempt('stageList', 'Could not reorder the stages.', () =>
        moveStage(event, pipelineId, id, direction)
      )) ?? { moved: true }
    );
  }
};
