import { fail, redirect } from '@sveltejs/kit';
import { createTask, getTaskFormOptions, type TaskValues } from '#lib/server/v2/tasks.js';
import { listTickets } from '#lib/server/v2/tickets.js';
import { listDeals } from '#lib/server/v2/deals.js';
import { listLeads } from '#lib/server/v2/leads.js';
import { projectChoice, projectChoices } from '#lib/server/v2/projects.js';
import { getModules } from '#lib/server/v2/modules.js';
import { isOn } from '#lib/v2/modules.js';
import { isUuid, projectOptions } from '#lib/v2/projects.js';
import {
  fieldsForNew,
  readCustomFields,
  saveRefusal
} from '#lib/server/v2/record-custom-fields.js';
import type { Actions, PageServerLoad } from './$types';

const NONE: { results: never[] } = { results: [] };

/**
 * The new-task form.
 *
 * A task has one parent (account, deal, ticket, lead or project), and the
 * form has to offer each, so this loads a catalogue for each. The accounts one comes free
 * with the task list endpoint; the other three are separate calls, run
 * concurrently. A picker that fails keeps its empty list rather than failing
 * the page: a form that can still write a task with no parent is more use
 * than a 500.
 */
export const load: PageServerLoad = async (event) => {
  // Asked directly: `parent()` would rerun the whole shell load.
  const modulesP = getModules(event);
  const when = (key: string) => modulesP.then((m) => isOn(m?.modules ?? null, key));
  const [options, tickets, deals, leads, customFields, projects] = await Promise.allSettled([
    getTaskFormOptions(event),
    when('tickets').then(async (on) =>
      on ? await listTickets(event, new URLSearchParams({ limit: '100' })) : NONE
    ),
    // Open deals only, matching what this picker offered before `listDeals`
    // stopped assuming it: attaching a task to a deal you already closed is
    // an edge case the picker does not need to carry by default.
    when('deals').then(async (on) =>
      on ? await listDeals(event, new URLSearchParams({ open: 'true', limit: '100' })) : NONE
    ),
    when('leads').then(async (on) =>
      on ? await listLeads(event, new URLSearchParams({ limit: '100' })) : NONE
    ),
    fieldsForNew(event.cookies, 'Task'),
    when('projects').then((on) => (on ? projectChoices(event) : []))
  ]);
  const projectList = projects.status === 'fulfilled' ? projects.value : [];
  // `?project=` opens the form attached to that project, from its Tasks tab,
  // read on its own when it is not among the picker's first 200.
  const wanted = event.url?.searchParams.get('project') ?? '';
  const current =
    projectList.find((p) => p.id === wanted) ??
    (isUuid(wanted) && (await when('projects')) ? await projectChoice(event, wanted) : null);
  const prefill = current ? { parent_kind: 'project', project: current.id } : null;

  const settled = options.status === 'fulfilled' ? options.value : { owners: [], accounts: [] };

  const parents: Record<string, { id: string; name: string }[]> = {
    project: projectOptions(projectList, current),
    account: settled.accounts ?? [],
    opportunity:
      deals.status === 'fulfilled'
        ? deals.value.results.map((d) => ({ id: d.id, name: d.name }))
        : [],
    case:
      tickets.status === 'fulfilled'
        ? tickets.value.results.map((t) => ({ id: t.id, name: t.name }))
        : [],
    lead:
      leads.status === 'fulfilled'
        ? leads.value.results.map((l) => ({
            id: l.id,
            name:
              `${l.first_name} ${l.last_name}`.trim() ||
              l.company_name ||
              l.email ||
              '(unnamed lead)'
          }))
        : []
  };

  return {
    modules: (await modulesP)?.modules ?? null,
    owners: settled.owners,
    customFields: customFields.status === 'fulfilled' ? customFields.value : [],
    prefill,
    parents
  };
};

/**
 * Read the one parent off the form.
 *
 * The form asks "attached to what?" once, a kind and an id, because the
 * model allows exactly one and now says so on every path. Four separate
 * pickers would have let somebody fill two and find out on submit.
 *
 * A chosen kind with no record is an error, not an empty parent. This
 * returned `{}` for that case and the task was created attached to nothing,
 * with a 303 that looked like it had worked, the same silent-success shape
 * the backend audit spent the morning removing. The `required` on the select
 * stops a browser getting here; it is not what makes it true.
 */
function readParent(form: FormData): { parent?: Record<string, string>; error?: string } {
  const kind = form.get('parent_kind')?.toString() ?? '';
  if (!kind) return { parent: {} };
  const id = form.get(`parent_${kind}`)?.toString() ?? '';
  if (!id) {
    return {
      error: 'Pick which record this is attached to, or set "Attached to" back to Nothing.'
    };
  }
  return { parent: { [kind]: id } };
}

/**
 * A refused create, with what the person typed. One shape for every refusal,
 * so the page can read `fieldErrors` whichever one it got.
 */
const refuse = (
  status: number,
  data: {
    values: TaskValues & { parent_kind: string };
    error: string;
    fieldErrors?: Record<string, string>;
  }
) => fail(status, data);

export const actions: Actions = {
  create: async (event) => {
    const form = await event.request.formData();
    const kind = form.get('parent_kind')?.toString() ?? '';
    const { parent, error: parentError } = readParent(form);

    const values: TaskValues = {
      title: form.get('title')?.toString().trim() ?? '',
      status: form.get('status')?.toString() || 'New',
      priority: form.get('priority')?.toString() || 'Medium',
      // An empty date input submits "", which the API reads as a bad date
      // rather than as "none". Null is the one that means no due date.
      due_date: form.get('due_date')?.toString() || null,
      description: form.get('description')?.toString().trim() ?? '',
      assigned_to: form
        .getAll('assigned_to')
        .map((v) => v.toString())
        .filter(Boolean),
      contacts: form.getAll('contacts').map(String).filter(Boolean),
      ...(parent ?? {})
    };

    const custom = await readCustomFields(event.cookies, 'Task', form);
    if (custom.refusal)
      return refuse(503, { values: { ...values, parent_kind: kind }, ...custom.refusal });
    if (custom.values) values.custom_fields = custom.values;

    if (parentError) {
      return refuse(400, { values: { ...values, parent_kind: kind }, error: parentError });
    }

    try {
      await createTask(event, values);
    } catch (err) {
      return refuse(400, {
        values: { ...values, parent_kind: kind },
        ...saveRefusal(err, custom.definitions, 'Could not save this task.')
      });
    }

    // `TaskListView.post` answers `{error: false, message: ...}` and not the
    // row, so there is no id to redirect to. The list is where the new task
    // is, and it is the page somebody working a queue wants next anyway; a
    // task made for a project goes back to that project's tasks.
    if (kind === 'project' && isUuid(values.project)) {
      redirect(303, `/projects/${values.project}?tab=tasks`);
    }
    redirect(303, '/tasks');
  }
};
