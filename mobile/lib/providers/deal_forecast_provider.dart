import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../data/models/deal_forecast.dart';
import '../services/api_service.dart';
import 'auth_provider.dart';

/// The forecast, with its people split over the given month (`YYYY-MM-DD`),
/// or over this month when it is null.
final dealForecastProvider = FutureProvider.autoDispose
    .family<DealForecast, String?>((ref, month) async {
      ref.watch(selectedOrgProvider.select((o) => o?.id));
      final response = await ApiService().get(
        ApiConfig.opportunitiesForecast(month),
      );
      final data = response.data;
      if (!response.success || data == null) {
        throw Exception(response.message ?? 'Could not load the forecast');
      }
      return DealForecast.fromJson(data);
    }, retry: (_, _) => null);
