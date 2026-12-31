part of '../ticket_detail_screen.dart';

class _TicketPickerSheet extends StatefulWidget {
  final String title;

  /// Tickets filtered here, by name or account, as the user types.
  final List<Ticket> tickets;

  /// When set, the list comes from the server instead: called with the query
  /// (debounced while typing) and shown as answered, never filtered here.
  final Future<ApiResponse<List<Ticket>>> Function(String query)? search;
  final ScrollController controller;
  const _TicketPickerSheet({
    required this.title,
    required this.controller,
    this.tickets = const [],
    this.search,
  });

  @override
  State<_TicketPickerSheet> createState() => _TicketPickerSheetState();
}

class _TicketPickerSheetState extends State<_TicketPickerSheet> {
  String _query = '';
  Timer? _debounce;

  /// Bumped per server search, so a slow answer to an older query is dropped
  /// rather than replacing a newer one.
  int _searchSeq = 0;
  bool _searching = false;
  String? _searchError;
  List<Ticket> _results = const [];

  @override
  void initState() {
    super.initState();
    if (widget.search != null) _runSearch('');
  }

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }

  void _onQueryChanged(String value) {
    setState(() => _query = value);
    if (widget.search == null) return;
    _debounce?.cancel();
    _debounce = Timer(
      const Duration(milliseconds: 300),
      () => _runSearch(value),
    );
  }

  Future<void> _runSearch(String query) async {
    final seq = ++_searchSeq;
    setState(() => _searching = true);
    final response = await widget.search!(query);
    if (!mounted || seq != _searchSeq) return;
    setState(() {
      _searching = false;
      _searchError = response.success ? null : response.message;
      _results = response.data ?? const [];
    });
  }

  @override
  Widget build(BuildContext context) {
    final q = _query.toLowerCase();
    final filtered = widget.search != null
        ? _results
        : q.isEmpty
        ? widget.tickets
        : widget.tickets
              .where(
                (t) =>
                    t.name.toLowerCase().contains(q) ||
                    (t.accountName?.toLowerCase().contains(q) ?? false),
              )
              .toList();
    final Widget? placeholder = filtered.isNotEmpty
        ? null
        : _searching
        ? const CircularProgressIndicator()
        : Padding(
            padding: const EdgeInsets.symmetric(horizontal: 24),
            child: Text(
              _searchError ?? 'No matching tickets',
              textAlign: TextAlign.center,
              style: AppTypography.body.copyWith(
                color: AppColors.textSecondary,
              ),
            ),
          );
    return Column(
      children: [
        Container(
          margin: const EdgeInsets.only(top: 12),
          width: 40,
          height: 4,
          decoration: BoxDecoration(
            color: AppColors.gray300,
            borderRadius: BorderRadius.circular(2),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
          child: Text(widget.title, style: AppTypography.h3),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
          child: TextField(
            autofocus: true,
            decoration: InputDecoration(
              hintText: 'Search tickets…',
              prefixIcon: const Icon(LucideIcons.search, size: 18),
              filled: true,
              fillColor: AppColors.gray50,
              contentPadding: const EdgeInsets.symmetric(vertical: 8),
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(10),
                borderSide: BorderSide(color: AppColors.border),
              ),
            ),
            onChanged: _onQueryChanged,
          ),
        ),
        Expanded(
          child: placeholder != null
              ? Center(child: placeholder)
              : ListView.builder(
                  controller: widget.controller,
                  itemCount: filtered.length,
                  itemBuilder: (_, i) {
                    final t = filtered[i];
                    return InkWell(
                      onTap: () => Navigator.pop(context, t),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 16,
                          vertical: 12,
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 8,
                              height: 8,
                              decoration: BoxDecoration(
                                color: t.priority.color,
                                shape: BoxShape.circle,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    t.name,
                                    style: AppTypography.body.copyWith(
                                      fontWeight: FontWeight.w500,
                                    ),
                                  ),
                                  if (t.accountName != null)
                                    Text(
                                      t.accountName!,
                                      style: AppTypography.caption.copyWith(
                                        color: AppColors.textSecondary,
                                      ),
                                    ),
                                ],
                              ),
                            ),
                            StatusBadge.fromTicketStatus(t.status),
                          ],
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}
