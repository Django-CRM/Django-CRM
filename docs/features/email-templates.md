# Email templates

Write an email once, then open it from any lead or contact with their name filled in. The API is
[Email templates](../api/email-templates.md).

## Sending one

1. Open a lead or a contact that has an email address.
2. Select **Email**.
3. Choose a template, or **Blank email**.

Your own mail app opens with the address, subject and message filled in. Read it, change what you
like, and send it from there: BottleCRM does not send it, so it comes from your own address and the
answer goes to you.

When something could not be filled in, such as a company name the lead does not have, the list says
so before you choose. The gap is left empty in the message.

On the web the form for logging the email opens as well. On the phone it is offered when you come
back to the app. See [Answering leads](answering-leads.md).

With an [email log address](email-log.md), the email is logged by itself instead: the address is
already filled in as Bcc, and no form is offered.

## Writing one

Open **Settings**, then **Email templates**, on the web or the phone. A template has a name, a
subject and a message of up to 2,000 characters. Select a field to add it to the message:

| Field | Filled in with |
| --- | --- |
| `%first_name%` | Their first name |
| `%last_name%` | Their last name |
| `%full_name%` | Their full name |
| `%company_name%` | Their company |
| `%my_name%` | The name of the person writing |
| `%my_email%` | The email address of the person writing |
| `%org_name%` | Your organization |

A field that does not exist, such as a misspelled one, is refused when you save.

## Who sees them

Everyone can write templates for themselves, and nobody else sees those. An admin can share one with
everyone; only an admin can change or delete a shared one.
