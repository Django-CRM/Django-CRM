# Saved views

A saved view is a name and a set of list filters, kept so a filtered list can be put back with
one tap instead of setting the same filters again. It holds the filters only, never the records:
opening a view runs the list again, so records added or changed since the view was saved show
up exactly as they would if the filters had been set by hand.

The code is `backend/common/saved_views.py` (which lists take a view, and what a view may hold)
and `backend/common/views/saved_view_views.py`. The API is in
[Saved views](../api/saved-views.md).

## Which lists have them

The six built-in record lists take saved views: leads, contacts, accounts, deals (the pipeline),
tickets and invoices. A custom object's record list takes them too, and so does a list an
installed app adds. Each list keeps its own views: a view saved on leads belongs to leads and
cannot be moved to another list, though the same name may be used again on a different list.

A view holds only filters its list actually reads, custom-field filters included. A filter the
list does not read, or a value it cannot parse, is refused when the view is saved rather than
stored to break the list every time the view is opened. A value that parses but matches nothing,
a status that no longer exists for example, is kept, exactly as the list itself would accept it.

## Saving and opening one

On the web, saved views are part of the view menu, the first button in the list's filter bar,
under the built-in views. Filter the list the way you want it, open the menu, choose **Save this
view**, type a name and choose **Save view**. The name is required and may be at most 100
characters.

To open a view, choose its name in the same menu. The list reloads with the view's filters in
the page address, like any other filter, so the back button undoes it and the address can be
copied to show somebody else the same filtered list. While a view's filters are showing, the
menu button carries the view's name. Changing a filter afterwards does not
change the saved view; save again under a new name to keep the changed set.

One case is worth knowing on tickets: no status filter means every status, so the open queue is
saved as its three open statuses, and a view with no status opens as All.

## Renaming and deleting

The pencil beside a view in the menu renames it. The delete action beside it asks for
confirmation first. Deleting a view removes the name and its filters only; the records it showed
are not touched.

Names must be different within one list, ignoring case, so `Hot leads` and `hot leads` cannot
both be saved for leads. Another person, or the same person on another list, may use the same
name.

A person may keep at most 25 views on one list. At that limit the menu says so and offers no
save form: delete a view to save another. Renaming a view still works at the limit.

## Who sees a view

A saved view is private to the person who saved it. Nobody else in the org sees it in their
menu, and that includes admins: an admin cannot list or open a member's views. There is no
sharing option and no way to make a view the default for a list, for yourself or for anyone
else. A list opens as it usually does until you pick a view from the menu.

Privacy cuts the other way too. A view cannot show its owner a record the list would not show
them anyway, because opening it only sends its filters back to the list, which applies its own
read rule.

If a list goes away, because its module is switched off in
[Modules](../getting-started/modules.md) or an installed app's list is removed, its views are
hidden rather than deleted. They come back, unchanged, when the list does.

## On the phone

The phone app has the same saved views, behind the bookmark button in the app bar of the same
lists. Tapping it opens a sheet listing your views for that list: tap one to put its filters
back, rename or delete it from its menu, or save the filters the list is showing now with
**Save current filters**. It is the same set of views as on the web, so a view saved on one
opens on the other.

Each screen saves only the filters it can show and set, and the web offers some filters a phone
screen has no control for. A view carrying those still opens on the phone, and the sheet says
how many filter values that screen cannot show, rather than narrowing the list by something
invisible. The same note appears in the web menu for a value the page cannot apply.
