import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/services/api_service.dart';

class DealDetailScreen extends StatelessWidget {
  const DealDetailScreen({required this.deal, super.key});

  final DealResult deal;

  @override
  Widget build(BuildContext context) {
    final calories = deal.calories != null
        ? deal.calories!.toStringAsFixed(0)
        : '--';
    final protein = deal.proteinG != null
        ? '${deal.proteinG!.toStringAsFixed(0)}g'
        : '--';
    final costPerProtein = deal.costPerProteinG != null
        ? '${deal.costPerProteinG!.toStringAsFixed(2)}¢'
        : '--';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Deal Details'),
        backgroundColor: primary,
        foregroundColor: white,
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            deal.restaurant,
            style: h2.copyWith(fontSize: 30, color: Colors.black87),
          ),
          const SizedBox(height: 8),
          Text(
            deal.item,
            style: h2.copyWith(fontSize: 22, color: Colors.black87),
          ),
          const SizedBox(height: 8),
          Text(
            'App: ${deal.app}',
            style: body.copyWith(fontSize: 16, color: Colors.black54),
          ),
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
                  '\$${deal.price.toStringAsFixed(2)}',
                  style: h2.copyWith(fontSize: 30),
                ),
                const SizedBox(height: 10),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    _stat('Calories', calories),
                    _stat('Protein', protein),
                    _stat('\$/Protein', costPerProtein),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),
          Text(
            'Fulfillment options (placeholder for app integrations)',
            style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
          ),
          const SizedBox(height: 10),
          _channelTile(
            'Uber Eats',
            'Delivery: \$${(deal.price + 2.50).toStringAsFixed(2)}',
            'Pickup: \$${deal.price.toStringAsFixed(2)}',
          ),
          _channelTile(
            'DoorDash',
            'Delivery: \$${(deal.price + 2.75).toStringAsFixed(2)}',
            'Pickup: \$${(deal.price + 0.50).toStringAsFixed(2)}',
          ),
          _channelTile(
            'Restaurant Direct',
            'Delivery: \$${(deal.price + 1.25).toStringAsFixed(2)}',
            'Pickup: \$${(deal.price - 0.50).toStringAsFixed(2)}',
          ),
          const SizedBox(height: 18),
          Text(
            'Later: deep links to each provider app/website and live pricing.',
            style: body.copyWith(color: Colors.black54),
          ),
        ],
      ),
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

  Widget _channelTile(String name, String line1, String line2) {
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
            name,
            style: body.copyWith(fontWeight: FontWeight.w700, fontSize: 15),
          ),
          const SizedBox(height: 4),
          Text(line1, style: body),
          Text(line2, style: body),
        ],
      ),
    );
  }
}
