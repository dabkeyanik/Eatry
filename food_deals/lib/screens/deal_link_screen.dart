import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../constants.dart';
import '../services/api_service.dart';
import 'deal_detail_screen.dart';

/// Resolves `/deals/<id>` — a deal arrived at from a shared link rather than by
/// tapping a card — into the normal detail screen.
///
/// The list screens hand [DealDetailScreen] a fully-populated [DealSummary]
/// they already have in memory. A cold link has only an id, so this refetches
/// the deal and rebuilds that summary first.
class DealLinkScreen extends StatefulWidget {
  const DealLinkScreen({required this.dealId, this.apiService, super.key});

  final String dealId;
  final ApiService? apiService;

  @override
  State<DealLinkScreen> createState() => _DealLinkScreenState();
}

class _DealLinkScreenState extends State<DealLinkScreen> {
  /// Mirrors HomeScreen's default so a linked deal is ranked the same way it
  /// was in the list it got shared from.
  static const _metric = 'lean_protein';

  late final ApiService _apiService = widget.apiService ?? ApiService();

  bool _loading = true;
  String? _error;
  DealSummary? _deal;
  String? _accessToken;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      // `get_deal_detail` is granted to `anon` — a signed-out visitor gets the
      // real deal, same as a signed-in one. The empty-string fallback is inert
      // for this read (see HomeScreen.accessToken's doc comment); only
      // save/claim actions on the resulting DealDetailScreen require a real
      // session, and those already throw client-side if attempted anonymously.
      final session = Supabase.instance.client.auth.currentSession;
      final detail = await _apiService.getDealDetail(
        accessToken: session?.accessToken ?? '',
        dealId: widget.dealId,
        metric: _metric,
      );

      if (!mounted) return;
      setState(() {
        _deal = DealSummary.fromDetail(detail);
        _accessToken = session?.accessToken ?? '';
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return Scaffold(
        backgroundColor: white,
        body: Center(child: CircularProgressIndicator(strokeWidth: 2)),
      );
    }

    final deal = _deal;
    final accessToken = _accessToken;
    if (deal != null && accessToken != null) {
      return DealDetailScreen(
        deal: deal,
        accessToken: accessToken,
        metric: _metric,
        apiService: _apiService,
      );
    }

    if (_error != null) {
      return Scaffold(
        backgroundColor: white,
        appBar: AppBar(backgroundColor: white, elevation: 0),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 32),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  "This deal isn't available",
                  style: h2,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 12),
                Text(
                  'It may have expired or been taken down.',
                  style: body,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 24),
                TextButton(onPressed: _load, child: const Text('Try again')),
              ],
            ),
          ),
        ),
      );
    }

    // Unreachable in practice: `_load` always sets `_deal` or `_error` before
    // `_loading` goes false. Kept as a safe fallback for the analyzer's sake.
    return Scaffold(
      backgroundColor: white,
      appBar: AppBar(backgroundColor: white, elevation: 0),
    );
  }
}
