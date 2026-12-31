import 'package:bottle_crm/screens/invoices/invoice_format.dart';
import 'package:bottle_crm/services/money_format.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('formatCompactMoney', () {
    test('picks K or M after rounding', () {
      expect(formatCompactMoney(999, symbol: '\$'), '\$999');
      expect(formatCompactMoney(1000, symbol: '\$'), '\$1.0K');
      expect(formatCompactMoney(999499, symbol: '\$'), '\$999K');
      expect(formatCompactMoney(999500, symbol: '\$'), '\$1.0M');
      expect(formatCompactMoney(999600, symbol: '\$'), '\$1.0M');
      expect(formatCompactMoney(1000000, symbol: '\$'), '\$1.0M');
      expect(formatCompactMoney(1500000, symbol: '\$'), '\$1.5M');
    });

    test('keeps the sign attached to the number', () {
      expect(formatCompactMoney(-999600, symbol: '\$'), '\$-1.0M');
      expect(formatCompactMoney(-999, symbol: '\$'), '\$-999');
    });

    test('keeps one decimal from 1,000 up to 10,000', () {
      expect(formatCompactMoney(999), '999');
      expect(formatCompactMoney(1000), '1.0K');
      expect(formatCompactMoney(5000), '5.0K');
      expect(formatCompactMoney(10000), '10K');
      expect(formatCompactMoney(999499), '999K');
      expect(formatCompactMoney(999500), '1.0M');
      expect(formatCompactMoney(999600), '1.0M');
      expect(formatCompactMoney(1500000), '1.5M');
    });

    test('shows the small deals from the issue with a decimal', () {
      expect(formatCompactMoney(1200, symbol: '\$'), '\$1.2K');
      expect(formatCompactMoney(1400, symbol: '\$'), '\$1.4K');
      expect(formatCompactMoney(-1200, symbol: '\$'), '\$-1.2K');
    });

    test('rolls 9,950 and up to a whole K, never 10.0K', () {
      expect(formatCompactMoney(9949), '9.9K');
      expect(formatCompactMoney(9950), '10K');
      expect(formatCompactMoney(9999), '10K');
    });
  });

  group('compactMoney', () {
    test('picks K or M after rounding', () {
      expect(compactMoney(999, '\$'), '\$999');
      expect(compactMoney(1000, '\$'), '\$1.0k');
      expect(compactMoney(999499, '\$'), '\$999.5k');
      expect(compactMoney(999500, '\$'), '\$1.0M');
      expect(compactMoney(999600, '\$'), '\$1.0M');
      expect(compactMoney(1000000, '\$'), '\$1.0M');
      expect(compactMoney(1500000, '\$'), '\$1.5M');
    });

    test('keeps a negative amount signed', () {
      expect(compactMoney(-999600, '\$'), '\$-1.0M');
      expect(compactMoney(-100, '\$'), '\$-100');
    });
  });
}
