import 'package:flutter/material.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import '../../core/theme/theme.dart';
import '../../data/models/deal_board.dart';
import '../../data/models/models.dart';
import '../../services/money_format.dart';
import '../cards/deal_card.dart';

/// Kanban Column Widget
/// Displays one stage of a deal pipeline. A card is draggable only when the
/// server said this viewer may move it (`can_move`).
class KanbanColumn extends StatelessWidget {
  final DealPipelineStage stage;

  /// The stage's colour in its pipeline. See [DealPipeline.colorOf].
  final Color color;
  final List<DealBoardCard> cards;

  /// Every deal in the stage, which the server can report beyond the cards it
  /// sent (it caps a column at 100). Null means [cards] is the whole column.
  final int? itemCount;
  final Function(Deal) onDealTap;
  final Function(Deal)? onDealLongPress;
  final Function(Deal, DealPipelineStage)? onDealMoved;
  final double width;
  final Set<String> selectedIds;

  const KanbanColumn({
    super.key,
    required this.stage,
    required this.color,
    required this.cards,
    this.itemCount,
    required this.onDealTap,
    this.onDealLongPress,
    this.onDealMoved,
    this.width = 300,
    this.selectedIds = const {},
  });

  List<Deal> get deals => [for (final card in cards) card.deal];

  /// The column's true size: the server's count when it sent fewer cards.
  int get total => itemCount != null && itemCount! > cards.length
      ? itemCount!
      : cards.length;
  bool get isTruncated => total > cards.length;

  /// Picks the currency that holds the largest total within this column so the
  /// header total isn't apples-to-oranges when an org keeps deals in multiple
  /// currencies. Only the cards on screen are summed, so a truncated column
  /// says so under its header.
  ({Currency currency, double total, bool mixed}) _dominantBucket() {
    if (deals.isEmpty) {
      return (currency: Currency.usd, total: 0, mixed: false);
    }
    final Map<Currency, double> totals = {};
    for (final deal in deals) {
      totals[deal.currency] = (totals[deal.currency] ?? 0) + deal.value;
    }
    final entries = totals.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    return (
      currency: entries.first.key,
      total: entries.first.value,
      mixed: entries.length > 1,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      width: width,
      margin: const EdgeInsets.symmetric(horizontal: 6),
      decoration: BoxDecoration(
        color: AppColors.gray50,
        borderRadius: AppLayout.borderRadiusLg,
      ),
      child: Column(
        children: [
          _buildHeader(),
          Expanded(
            child: DragTarget<Deal>(
              onWillAcceptWithDetails: (details) {
                return details.data.stage != stage.code;
              },
              onAcceptWithDetails: (details) {
                onDealMoved?.call(details.data, stage);
              },
              builder: (context, candidateData, rejectedData) {
                final isHighlighted = candidateData.isNotEmpty;

                return AnimatedContainer(
                  duration: AppDurations.fast,
                  decoration: BoxDecoration(
                    color: isHighlighted
                        ? color.withValues(alpha: 0.1)
                        : Colors.transparent,
                    borderRadius: const BorderRadius.vertical(
                      bottom: Radius.circular(16),
                    ),
                    border: isHighlighted
                        ? Border.all(
                            color: color.withValues(alpha: 0.5),
                            width: 2,
                          )
                        : null,
                  ),
                  child: cards.isEmpty
                      ? _buildEmptyState(isHighlighted)
                      : ListView.builder(
                          padding: const EdgeInsets.all(12),
                          itemCount: cards.length,
                          itemBuilder: (context, index) {
                            final deal = cards[index].deal;
                            final steps = cards[index].steps;
                            final selected = selectedIds.contains(deal.id);
                            // A deal this viewer may not move is a plain
                            // card: no drag, and so no way into a move.
                            if (!cards[index].canMove) {
                              return DealCard(
                                deal: deal,
                                onTap: () => onDealTap(deal),
                                isSelected: selected,
                                steps: steps,
                              );
                            }
                            return LongPressDraggable<Deal>(
                              data: deal,
                              feedback: Material(
                                elevation: 8,
                                borderRadius: AppLayout.borderRadiusLg,
                                child: SizedBox(
                                  width: width - 24,
                                  child: DealCard(
                                    deal: deal,
                                    isDragging: true,
                                    steps: steps,
                                  ),
                                ),
                              ),
                              childWhenDragging: Opacity(
                                opacity: 0.3,
                                child: DealCard(deal: deal, steps: steps),
                              ),
                              onDragStarted: selected
                                  ? null
                                  : () => onDealLongPress?.call(deal),
                              // No onLongPress here: DealCard's own long-press
                              // recognizer sits deeper in the tree than this
                              // LongPressDraggable and shares the same 500ms
                              // deadline, so it would win the gesture arena and
                              // the drag would never start. Selection is still
                              // reachable, onDragStarted above enters selection
                              // mode, and tapping toggles it once in that mode.
                              child: DealCard(
                                deal: deal,
                                onTap: () => onDealTap(deal),
                                isSelected: selected,
                                steps: steps,
                              ),
                            );
                          },
                        ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildHeader() {
    final bucket = _dominantBucket();
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        border: Border(bottom: BorderSide(color: AppColors.border, width: 1)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(color: color, shape: BoxShape.circle),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  stage.label,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: AppTypography.label.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppColors.gray200,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  '$total',
                  style: AppTypography.caption.copyWith(
                    fontWeight: FontWeight.w600,
                    color: AppColors.textSecondary,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              Text(
                // An empty stage has no currency to show a zero in.
                total == 0
                    ? ''
                    : formatCompactMoney(
                        bucket.total,
                        symbol: bucket.currency.symbol,
                      ),
                style: AppTypography.caption.copyWith(
                  color: AppColors.textSecondary,
                ),
              ),
              if (bucket.mixed) ...[
                const SizedBox(width: 4),
                Text(
                  '+ mixed',
                  style: AppTypography.caption.copyWith(
                    color: AppColors.textTertiary,
                    fontStyle: FontStyle.italic,
                  ),
                ),
              ],
            ],
          ),
          if (isTruncated) ...[
            const SizedBox(height: 4),
            Text(
              'Showing the first ${cards.length}. Filter to see the rest.',
              style: AppTypography.caption.copyWith(
                color: AppColors.textTertiary,
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildEmptyState(bool highlighted) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              highlighted ? LucideIcons.arrowDownCircle : LucideIcons.inbox,
              size: 32,
              color: highlighted ? color : AppColors.gray300,
            ),
            const SizedBox(height: 8),
            Text(
              highlighted
                  ? 'Drop to move to ${stage.label}'
                  : 'No deals in ${stage.label}',
              textAlign: TextAlign.center,
              style: AppTypography.caption.copyWith(
                color: highlighted ? color : AppColors.textTertiary,
                fontWeight: highlighted ? FontWeight.w600 : FontWeight.normal,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// One column of a board that is not the deal pipeline: the same chrome as
/// [KanbanColumn] (header with a count, a drop highlight, long-press drag),
/// around cards the caller builds. [accepts] says whether a card may be
/// dropped here, so a column that refuses never highlights.
class BoardColumn<T extends Object> extends StatelessWidget {
  const BoardColumn({
    super.key,
    required this.title,
    required this.color,
    required this.count,
    required this.cards,
    required this.cardBuilder,
    required this.accepts,
    required this.onDrop,
    this.draggable,
    this.width = 300,
    this.emptyLabel = 'Nothing here',
    this.footnote,
  });

  final String title;
  final Color color;

  /// Every item in the column, which can exceed [cards] (the server caps it).
  final int count;
  final List<T> cards;
  final Widget Function(T card, {bool dragging}) cardBuilder;
  final bool Function(T card) accepts;
  final void Function(T card) onDrop;

  /// Null makes every card draggable.
  final bool Function(T card)? draggable;
  final double width;
  final String emptyLabel;
  final String? footnote;

  bool get _truncated => count > cards.length;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: width,
      margin: const EdgeInsets.symmetric(horizontal: 6),
      decoration: BoxDecoration(
        color: AppColors.gray50,
        borderRadius: AppLayout.borderRadiusLg,
      ),
      child: Column(
        children: [
          _header(),
          Expanded(
            child: DragTarget<T>(
              onWillAcceptWithDetails: (details) => accepts(details.data),
              onAcceptWithDetails: (details) => onDrop(details.data),
              builder: (context, candidates, _) {
                final highlighted = candidates.isNotEmpty;
                return AnimatedContainer(
                  duration: AppDurations.fast,
                  decoration: BoxDecoration(
                    color: highlighted
                        ? color.withValues(alpha: 0.1)
                        : Colors.transparent,
                    borderRadius: const BorderRadius.vertical(
                      bottom: Radius.circular(16),
                    ),
                    border: highlighted
                        ? Border.all(
                            color: color.withValues(alpha: 0.5),
                            width: 2,
                          )
                        : null,
                  ),
                  child: cards.isEmpty
                      ? Center(
                          child: Padding(
                            padding: const EdgeInsets.all(24),
                            child: Text(
                              highlighted
                                  ? 'Drop to move to $title'
                                  : emptyLabel,
                              textAlign: TextAlign.center,
                              style: AppTypography.caption.copyWith(
                                color: highlighted
                                    ? color
                                    : AppColors.textTertiary,
                              ),
                            ),
                          ),
                        )
                      : ListView.builder(
                          padding: const EdgeInsets.all(12),
                          itemCount: cards.length,
                          itemBuilder: (context, i) {
                            final card = cards[i];
                            if (draggable?.call(card) == false) {
                              return cardBuilder(card, dragging: false);
                            }
                            return LongPressDraggable<T>(
                              data: card,
                              feedback: Material(
                                color: Colors.transparent,
                                child: SizedBox(
                                  width: width - 24,
                                  child: cardBuilder(card, dragging: true),
                                ),
                              ),
                              childWhenDragging: Opacity(
                                opacity: 0.3,
                                child: cardBuilder(card, dragging: false),
                              ),
                              child: cardBuilder(card, dragging: false),
                            );
                          },
                        ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _header() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        border: Border(bottom: BorderSide(color: AppColors.border, width: 1)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(color: color, shape: BoxShape.circle),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: AppTypography.label.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppColors.gray200,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  '$count',
                  style: AppTypography.caption.copyWith(
                    fontWeight: FontWeight.w600,
                    color: AppColors.textSecondary,
                  ),
                ),
              ),
            ],
          ),
          if (footnote != null) ...[
            const SizedBox(height: 4),
            Text(
              footnote!,
              style: AppTypography.caption.copyWith(
                color: AppColors.textTertiary,
              ),
            ),
          ],
          if (_truncated) ...[
            const SizedBox(height: 4),
            Text(
              'Showing the first ${cards.length}. Filter to see the rest.',
              style: AppTypography.caption.copyWith(
                color: AppColors.textTertiary,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
