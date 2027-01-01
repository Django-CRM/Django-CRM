# Contacts and Accounts

Contacts and Accounts help you manage the people and organizations you work with in BottleCRM.

An **Account** represents a company or organization. A **Contact** represents an individual person associated with a company or organization.

You can create and manage both records, connect contacts to accounts, assign owners, organize records with tags and teams, and view related business information.

## Creating a Contact

1. Open **Contacts** from the main navigation.
2. Select **New contact**.
3. Enter the contact's first name and last name. These fields are required.
4. Optionally provide an email address, phone number, job title and department.
5. Select an existing Account if the person belongs to a company.
6. You can also provide an organization name as text without linking an Account.
7. Set the owner and other available details.
8. Select **Create contact** to save the record.

An email address must be unique within the organization. You can also configure marketing consent and the do-not-call setting.

## Creating an Account

1. Open **Accounts** from the main navigation.
2. Select **New account**.
3. Enter the Account name. This field is required.
4. Optionally provide the industry, email, phone number and website.
5. Add company information such as employee count and annual revenue.
6. Provide the address and other available details.
7. Select an owner.
8. Select **Create account** to save the record.

The Account name must be unique within the organization.

## Contacts and Accounts Relationship

Contacts and Accounts are connected to help you manage business relationships.

- An Account represents a company or organization.
- A Contact represents an individual person.
- A Contact can be created without linking it to an Account.
- You can associate a Contact with an existing Account when creating or editing the Contact.
- The Contact's organization name can also be stored as text without creating an Account.

### Managing Contacts from an Account

1. Open **Accounts**.
2. Select an Account to open its detail page.
3. Find the **People** section.
4. View the Contacts associated with that Account.
5. Add a new Contact directly from the Account using the option to add a person.

When creating a Contact from an Account, the Account is preselected automatically.

## Editing a Contact

1. Open **Contacts**.
2. Select the Contact you want to update.
3. Select **Edit**.
4. Update the available information, such as name, email, phone, job title, department and owner.
5. You can also update the primary Account, organization name, LinkedIn URL, address, notes and marketing preferences.
6. Select **Save changes**.

You can also mark a Contact as inactive using the **Still works here** setting.

### When Email Does Not Reach a Contact

If an email to a contact came back, or they unsubscribed from your optional emails, their page says so
under the email address. Check the address with them and correct it. If the address was right, for
example because their mail server was down, an admin can choose **Try this address again**. This works
once per address.

## Editing an Account

1. Open **Accounts**.
2. Select the Account you want to update.
3. Select **Edit**.
4. Update the Account name, industry, owner, email, phone and website.
5. You can also update employee count, annual revenue, address and notes.
6. Select **Save changes**.

The Account name must remain unique within the organization.

Changes to Contacts and Accounts are saved to their respective records.

## Managing Contacts and Accounts

### Contacts List

The Contacts page provides a list of contact records with information such as:

- Name
- Account
- Reachable on
- Email
- Owner
- Last updated date

You can use the available filters to organize the Contacts list.

The page also provides options to import contacts, export records, and create new contacts.

### Accounts List

The Accounts page displays company information, including:

- Account name
- Industry
- Won and open pipeline (when the Deals module is enabled)
- Past-due invoices (when the Invoices module is enabled)
- Tickets (when the Tickets module is enabled)

You can use filters and saved views to organize the Accounts list. You can also export accounts and create new ones.

### Bulk Actions

Select multiple records to perform bulk actions.

Contacts and Accounts support these bulk actions:

- **Assign:** Assign selected records to people.
- **Add tags:** Add one or more tags to selected records.
- **Remove tags:** Remove selected tags from records.
- **Add to a team:** Add selected records to a team.

## Importing Contacts

BottleCRM allows you to import contacts using CSV and Excel spreadsheets.

1. Open **Contacts**.
2. Select **Import**.
3. Choose a `.csv` or `.xlsx` file, or drag and drop it into the upload area.
4. Review the automatically suggested column mappings.
5. Select the correct Contact field for each spreadsheet column.
6. Choose **Don't import** for columns you do not want to import.
7. Review the preview, including valid and skipped rows.
8. Select **Import** to create the Contacts.

The importer supports files up to 5 MB.

### Import Templates and Skipped Rows

- Select **Download a template** to get a sample CSV file.
- Review skipped rows and their reasons before importing.
- Select **Download skipped rows** to save skipped records as a CSV file.

The preview does not create records. Contacts are created only after you select **Import**.

Import access is available to organization admins, Django superusers and members with sales access.

## Importing Accounts

Accounts are imported the same way: open **Accounts**, choose **Import** and pick a spreadsheet. An account whose name you already have is skipped. Exports from HubSpot, Salesforce, Zoho CRM and Pipedrive are recognized.

## Permissions and Access

BottleCRM restricts access to Contacts and Accounts within each organization.

### Account Access

- Organization admins can access all Accounts in their organization.
- The Account creator can access their Account.
- Users assigned to an Account can access it.
- A manager can access the Accounts created by or assigned to the people in their teams.
- Other users cannot access Accounts they are not permitted to view.

Only organization admins and the Account creator can delete an Account.

### Contact Access

- Organization admins can access all Contacts in their organization.
- The Contact creator can access their Contact.
- Users directly assigned to a Contact can access it.
- Users assigned to an Account associated with a Contact can also access that Contact.
- A manager can access the Contacts that the people in their teams can access.

Only organization admins and the Contact creator can delete a Contact.

Access restrictions also apply when linking Contacts to other records. See [Managers](managers.md) for what a manager can reach.

## Deleting and Restoring Records

Contacts and Accounts can be deleted by users who have the required permissions.

When a Contact or Account is deleted, it is moved to the **Recycle bin** rather than being permanently deleted immediately.

### Restoring Records

1. Open **Settings**.
2. Select **Recycle bin**.
3. Find the deleted Contact or Account.
4. Select the restore option if you want to recover the record.

Deleted records remain in the Recycle bin for 30 days.

Organization admins can view and restore all deleted records in their organization. Other members can view and restore only records they deleted.

For more information, see the [Recycle bin guide](recycle-bin.md).
