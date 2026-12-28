import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/theme/theme.dart';
import '../../data/models/models.dart';
import '../../screens/invoices/invoice_format.dart' show money;
import '../../services/org_date.dart';

/// Asks before [deal] moves to the won or lost stage [target], and which day
/// it closed: until then its close date is only an expectation. Answers the
/// day, today unless another was picked, or null when cancelled.
Future<DateTime?> confirmDealClose(
  BuildContext context,
  Deal deal,
  DealPipelineStage target,
) {
  final won = target.isWon;
  var day = orgToday();
  return showDialog<DateTime>(
    context: context,
    builder: (context) => StatefulBuilder(
      builder: (context, setState) => AlertDialog(
        scrollable: true,
        title: Text(won ? 'Mark as Won?' : 'Mark as Lost?'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              won
                  ? 'Closing "${deal.title}" as Won will lock in ${money(deal.value, deal.currency.symbol)}. You can still reopen it later.'
                  : 'Closing "${deal.title}" as Lost will move it out of the active pipeline.',
            ),
            const SizedBox(height: 16),
            InkWell(
              onTap: () async {
                final picked = await showDatePicker(
                  context: context,
                  initialDate: day,
                  firstDate: DateTime(2000),
                  lastDate: addDays(orgToday(), 1),
                );
                if (picked != null) setState(() => day = picked);
              },
              child: InputDecorator(
                decoration: const InputDecoration(
                  labelText: 'Closed on',
                  suffixIcon: Icon(LucideIcons.calendar, size: 18),
                ),
                child: Text(DateFormat('d MMM yyyy').format(day)),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, day),
            child: Text(
              won ? 'Mark Won' : 'Mark Lost',
              style: TextStyle(
                color: won ? AppColors.success600 : AppColors.danger600,
              ),
            ),
          ),
        ],
      ),
    ),
  );
}
