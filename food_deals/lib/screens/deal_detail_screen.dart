import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/services/delivery_app_linker.dart';

class DealDetailScreen extends StatefulWidget {
  const DealDetailScreen({
    required this.deal,
    required this.accessToken,
    required this.metric,
    this.apiService,
    super.key,
  });

  final DealSummary deal;
  final String accessToken;
  final String metric;
  final ApiService? apiService;

  @override
  State<DealDetailScreen> createState() => _DealDetailScreenState();
}

class _DealDetailScreenState extends State<DealDetailScreen> {
  late final ApiService _apiService = widget.apiService ?? ApiService();
  late Future<DealDetailResult> _detailFuture;

  @override
  void initState() {
    super.initState();
    _detailFuture = _apiService.getDealDetail(
      accessToken: widget.accessToken,
      dealId: widget.deal.dealId,
      metric: widget.metric,
    );
  }

  String _slugifyStoreName(String name) {
    return name
        .toLowerCase()
        .replaceAll(RegExp(r'[^a-z0-9\s-]'), '')
        .trim()
        .replaceAll(RegExp(r'\s+'), '-');
  }

  Future<void> _openProvider(
    BuildContext context,
    String provider,
    String title,
    DealDetailResult detail,
  ) async {
    final launched = await DeliveryAppLinker.openStore(
      platform: provider,
      storeData: {
        'listingUrl': widget.deal.listingUrl,
        'storeUuid': widget.deal.storeExternalId,
        'storeSlug': _slugifyStoreName(
          detail.brandName.isNotEmpty
              ? detail.brandName
              : widget.deal.restaurant,
        ),
        'itemSlug': _slugifyStoreName(widget.deal.title),
      },
    );

    if (!context.mounted || launched) {
      return;
    }

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Could not open $title for this deal yet.')),
    );
  }

  Widget _badge(String text) {
    return Chip(
      label: Text(text, style: body.copyWith(color: Colors.black87)),
      backgroundColor: const Color(0xFFECECEC),
    );
  }

  Widget _stat(String label, String value) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: body.copyWith(color: Colors.black54)),
        const SizedBox(height: 3),
        Text(value, style: h2.copyWith(fontSize: 18, color: Colors.black87)),
      ],
    );
  }

  Widget _optionTile(DealOptionResult option) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: textfieldColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            option.optionLabel ?? 'Option #${option.overallRank}',
            style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
          ),
          const SizedBox(height: 4),
          Text(
            'Out of pocket: ${option.price != null ? '\$${option.price!.toStringAsFixed(2)}' : '--'}'
            ' • Protein/\$: ${option.proteinPerDollar?.toStringAsFixed(2) ?? '--'}',
            style: body,
          ),
          const SizedBox(height: 8),
          ...option.items.map(
            (item) => Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Text(
                '${item.quantity}x ${item.name}'
                '${item.proteinG != null ? ' • ${item.proteinG!.toStringAsFixed(0)}g protein' : ''}',
                style: body.copyWith(color: Colors.black87),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _providerOpenTile({
    required BuildContext context,
    required String provider,
    required String title,
    required DealDetailResult detail,
  }) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: textfieldColor),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
            ),
          ),
          TextButton(
            onPressed: () => _openProvider(context, provider, title, detail),
            child: const Text('Go to Deal'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Deal Details'),
        backgroundColor: primary,
        foregroundColor: white,
      ),
      body: FutureBuilder<DealDetailResult>(
        future: _detailFuture,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(
              child: CircularProgressIndicator(color: primary),
            );
          }

          if (snapshot.hasError) {
            return Padding(
              padding: const EdgeInsets.all(24),
              child: Center(
                child: Text(
                  snapshot.error.toString().replaceFirst('Exception: ', ''),
                  style: body.copyWith(color: Colors.red),
                  textAlign: TextAlign.center,
                ),
              ),
            );
          }

          final detail = snapshot.data;
          if (detail == null) {
            return Center(
              child: Text(
                'No detail available for this deal yet.',
                style: body.copyWith(color: Colors.black54),
              ),
            );
          }

          final topOption = detail.options.isNotEmpty
              ? detail.options.first
              : null;
          final calories = topOption?.calories != null
              ? topOption!.calories!.toStringAsFixed(0)
              : '--';
          final protein = topOption?.proteinG != null
              ? '${topOption!.proteinG!.toStringAsFixed(0)}g'
              : '--';
          final proteinPerDollar = topOption?.proteinPerDollar != null
              ? topOption!.proteinPerDollar!.toStringAsFixed(2)
              : '--';
          final regularPrice =
              topOption?.regularPrice ?? widget.deal.regularPrice;

          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text(
                detail.brandName,
                style: h2.copyWith(fontSize: 30, color: Colors.black87),
              ),
              const SizedBox(height: 8),
              Text(
                detail.title,
                style: h2.copyWith(fontSize: 22, color: Colors.black87),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _badge(detail.dealType.replaceAll('_', ' ')),
                  if (detail.requiresApp) _badge('App required'),
                  if (detail.requiresLoyalty) _badge('Rewards'),
                  if (detail.minPurchaseAmount != null)
                    _badge(
                      'Min \$${detail.minPurchaseAmount!.toStringAsFixed(0)}',
                    ),
                ],
              ),
              if (detail.summary != null &&
                  detail.summary!.trim().isNotEmpty) ...[
                const SizedBox(height: 14),
                Text(
                  detail.summary!,
                  style: body.copyWith(fontSize: 16, color: Colors.black54),
                ),
              ],
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: const Color(0xFFF7F7F7),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: const Color(0xFFE1E1E1)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      topOption?.price != null
                          ? '\$${topOption!.price!.toStringAsFixed(2)}'
                          : '\$${widget.deal.price.toStringAsFixed(2)}',
                      style: h2.copyWith(fontSize: 30),
                    ),
                    if (regularPrice != null)
                      Text(
                        '\$${regularPrice.toStringAsFixed(2)} regular',
                        style: body.copyWith(
                          color: Colors.black45,
                          decoration: TextDecoration.lineThrough,
                        ),
                      ),
                    const SizedBox(height: 10),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        _stat('Calories', calories),
                        _stat('Protein', protein),
                        _stat('Protein/\$', proteinPerDollar),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 18),
              Text(
                'Open in delivery app',
                style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
              ),
              const SizedBox(height: 10),
              _providerOpenTile(
                context: context,
                provider: 'ubereats',
                title: 'Uber Eats',
                detail: detail,
              ),
              _providerOpenTile(
                context: context,
                provider: 'doordash',
                title: 'DoorDash',
                detail: detail,
              ),
              const SizedBox(height: 18),
              Text(
                'If the app is not installed, we automatically open provider web.',
                style: body.copyWith(color: Colors.black54),
              ),
              const SizedBox(height: 18),
              Text(
                'Evaluated options',
                style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
              ),
              const SizedBox(height: 10),
              ...detail.options.map(_optionTile),
            ],
          );
        },
      ),
    );
  }
}
