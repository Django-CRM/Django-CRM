import 'package:flutter/material.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../providers/reports_provider.dart';
import '../../widgets/common/common.dart';

/// A report, or something it needs, did not load. A report that is gone is
/// said to be gone, with no button that could never work.
class ReportLoadError extends StatelessWidget {
  const ReportLoadError({
    super.key,
    required this.title,
    required this.error,
    required this.onRetry,
    this.what = 'report',
  });

  final String title;
  final Object error;
  final VoidCallback onRetry;

  /// "report" or "dashboard".
  final String what;

  @override
  Widget build(BuildContext context) {
    if (error is ReportGone) {
      return EmptyState(
        icon: LucideIcons.chartColumn,
        title: 'This $what is not available',
        description: what == 'report'
            ? reportGoneMessage
            : 'It may have been deleted or stopped being shared.',
      );
    }
    return EmptyState(
      icon: LucideIcons.circleAlert,
      title: title,
      description: error.toString().replaceFirst('Exception: ', ''),
      actionLabel: 'Try again',
      onAction: onRetry,
    );
  }
}
