import 'package:sendoh_organizer/core/i18n.dart';
import 'package:sendoh_organizer/features/people/person_payments.dart';
import 'package:sendoh_organizer/features/account/signed_in_phones.dart';
import 'package:sendoh_organizer/features/account/account.dart'
    show openSendohPage;
import 'package:sendoh_organizer/features/account/money_numbers.dart'
    show MoneyNumbersSection;
import 'package:flutter/material.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/features/collections/invitations.dart';
import 'package:sendoh_organizer/main.dart' show CollectionDetail;
import 'package:sendoh_organizer/core/push_service.dart';
import 'package:sendoh_organizer/features/collections/contribution_checkout.dart';
import 'package:sendoh_organizer/features/people/money_requests.dart';
import 'package:sendoh_organizer/features/collections/settlement.dart'
    show SettlementScreen;

class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({
    super.key,
    required this.api,
    required this.userId,
    this.initialNotificationId,
  });

  final SendohApi api;
  final String userId;
  final String? initialNotificationId;

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  List<dynamic> rows = [];
  String? cursor, error;
  bool busy = false;
  bool changingPush = false;
  bool pushAvailable = false;
  bool optedIn = false;

  @override
  void initState() {
    super.initState();
    load();

    final id = widget.initialNotificationId;
    if (id != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) async {
        if (!mounted) {
          return;
        }

        try {
          final item = await widget.api.request('/me/notifications/$id');
          if (mounted) {
            await open(Map<String, dynamic>.from(item));
          }
        } catch (e) {
          if (mounted) {
            setState(() => error = '$e');
          }
        }
      });
    }

    PushService.updates.addListener(onUpdate);
  }

  @override
  void dispose() {
    PushService.updates.removeListener(onUpdate);
    super.dispose();
  }

  void onUpdate() {
    PushService.pendingOpen = false;
    if (!busy) {
      load();
    }
  }

  Future<void> load({bool more = false}) async {
    if (busy) {
      return;
    }

    setState(() {
      busy = true;
      error = null;
    });

    try {
      final query = more && cursor != null
          ? '?before=${Uri.encodeQueryComponent(cursor!)}'
          : '';
      final data = await widget.api.request('/me/notifications$query');
      final opt = await PushService.optedIn(widget.userId);

      if (mounted) {
        setState(() {
          rows = more
              ? [...rows, ...data['items']]
              : List<dynamic>.from(data['items']);
          cursor = data['next_cursor'] as String?;
          pushAvailable = data['push_available'] == true;
          optedIn = opt;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => error = '$e');
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  /// Clear one notification, or all of them (item == null). Records stay.
  Future<void> clear(Map<String, dynamic>? item) async {
    final messenger = ScaffoldMessenger.of(context);
    if (item == null) {
      final ok = await showDialog<bool>(
          context: context,
          builder: (d) => AlertDialog(
                title: Text(t('Clear all notifications?')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(d, false),
                      child: Text(t('Cancel'))),
                  TextButton(
                      onPressed: () => Navigator.pop(d, true),
                      child: Text(t('Clear'))),
                ],
              ));
      if (ok != true || !mounted) return;
    }
    final before = rows;
    setState(() => rows = item == null
        ? []
        : rows.where((r) => (r as Map)['id'] != item['id']).toList());
    try {
      await widget.api.request(
          item == null
              ? '/me/notifications/clear-all'
              : '/me/notifications/${item['id']}/clear',
          body: {});
    } catch (_) {
      if (mounted) setState(() => rows = before);
      messenger.showSnackBar(
          SnackBar(content: Text(t('Couldn’t clear that. Try again.'))));
    }
  }

  Future<void> togglePush() async {
    setState(() => changingPush = true);

    try {
      String message;
      if (optedIn) {
        await PushService.disable(widget.api, widget.userId);
        message = t(
            'Push alerts disabled on this device. Your inbox is still available.');
      } else {
        message = await PushService.enable(widget.api, widget.userId);
      }

      if (!mounted) {
        return;
      }

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(message)),
      );
      await load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
              content: Text(t('Could not update push alerts: {e}', {'e': e}))),
        );
      }
    } finally {
      if (mounted) {
        setState(() => changingPush = false);
      }
    }
  }

  Future<void> open(Map<String, dynamic> item) async {
    try {
      await widget.api.request(
        '/me/notifications/${item['id']}/read',
        body: {},
      );

      if (!mounted) {
        return;
      }

      if (item['order_id'] != null) {
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) =>
                PersonCheckout(api: widget.api, orderId: item['order_id'])));
      } else if (item['request_id'] != null) {
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) =>
                MoneyRequestDetail(api: widget.api, id: item['request_id'])));
      } else if (item['kind'] == 'RECEIVING_CHANGED') {
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => Scaffold(
                appBar: AppBar(title: Text(t('Mobile money numbers'))),
                body: ListView(padding: const EdgeInsets.all(20), children: [
                  MoneyNumbersSection(api: widget.api, showTitle: false)
                ]))));
      } else if (item['kind'] == 'ADMIN_ALERT') {
        // For the people running Sendoh: the dashboard has the details.
        await openSendohPage('/admin');
      } else if (item['kind'] == 'NEW_SIGN_IN') {
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => SignedInPhonesScreen(api: widget.api)));
      } else if (item['kind'] == 'RECEIVING_SETUP_NEEDED') {
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => ReceivingDetails(api: widget.api)));
      } else if (['SETTLEMENT_DELIVERED', 'SETTLEMENT_REVIEW']
          .contains(item['kind'])) {
        // Organizer: the same screen that shows Sending → Delivered.
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => SettlementScreen(
                api: widget.api,
                collectionId: item['collection_id'],
                collectionName: item['collection_name'] ?? t('Collection'))));
      } else if (item['kind'] == 'CONTRIBUTION_CONFIRMED' ||
          item['kind'] == 'CASH_FLAGGED') {
        // Organizer: open the collection, where the member's row now shows it.
        final data =
            await widget.api.request('/collections/${item['collection_id']}');
        if (!mounted) {
          return;
        }
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => CollectionDetail(
                api: widget.api, data: Map<String, dynamic>.from(data))));
      } else if (item['kind'] == 'CONTRIBUTION_RECEIPT') {
        // Payer: open the exact confirmed contribution and its record.
        final payment = await widget.api
            .request('/provider-payments/${item['payment_id']}');
        if (!mounted) {
          return;
        }
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => ContributionCheckout(
                api: widget.api,
                collectionId: item['collection_id'],
                collection: item['collection_name'] ?? t('Collection'),
                name: t('your verified profile'),
                existing: Map<String, dynamic>.from(payment))));
      } else if (item['kind'] == 'TEST_PAYMENT') {
        bool organizer = false;
        try {
          await widget.api.request('/collections/${item['collection_id']}');
          organizer = true;
        } on ApiException catch (e) {
          if (e.status != 404) {
            rethrow;
          }
        }
        if (!mounted) {
          return;
        }
        await Navigator.of(context).push(MaterialPageRoute<void>(
            builder: (_) => ContributionHistory(
                api: widget.api,
                collectionId: item['collection_id'],
                organizer: organizer)));
      } else if (['ACCEPTED', 'DECLINED'].contains(item['kind'])) {
        final data = await widget.api.request(
          '/collections/${item['collection_id']}',
        );

        if (!mounted) {
          return;
        }

        await Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => CollectionDetail(
              api: widget.api,
              data: Map<String, dynamic>.from(data),
            ),
          ),
        );
      } else if (item['participant_id'] != null) {
        final version = item['invitation_version'];
        final query = version == null
            ? ''
            : '?version=${Uri.encodeQueryComponent(version.toString())}';

        final detail = await widget.api.request(
          '/me/invitations/${item['participant_id']}$query',
        );

        if (!mounted) {
          return;
        }

        await Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => InvitationDetail(
              api: widget.api,
              invitation: Map<String, dynamic>.from(detail),
            ),
          ),
        );
      } else {
        await Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => InvitationsScreen(api: widget.api),
          ),
        );
      }

      if (mounted) {
        await load();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('$e')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: Text(t('Notifications')),
          actions: [
            if (rows.isNotEmpty)
              TextButton(
                onPressed: busy ? null : () => clear(null),
                child: Text(t('Clear all')),
              ),
          ],
        ),
        body: RefreshIndicator(
          onRefresh: () => load(),
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(22),
            children: [
              SurfaceCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      t('Notification preferences'),
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      pushAvailable && PushService.enabled
                          ? (optedIn
                              ? t('Alerts are on by default, subject to your phone’s notification permission. Names and amounts stay inside the app.')
                              : t('Alerts are off on this device. Your updates still appear here.'))
                          : t('Push is not configured yet. Your updates will still appear here.'),
                      style: const TextStyle(fontSize: 13, height: 1.6),
                    ),
                    if (pushAvailable &&
                        PushService.enabled &&
                        widget.userId.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      OutlinedButton(
                        onPressed: changingPush ? null : togglePush,
                        child: Text(
                          changingPush
                              ? t('Updating…')
                              : optedIn
                                  ? t('Turn alerts off')
                                  : t('Turn alerts on'),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(height: 24),
              if (busy) const LinearProgressIndicator(),
              if (error != null) ...[
                Text(
                  error!,
                  style: const TextStyle(color: SendohColors.red),
                ),
                TextButton(
                  onPressed: busy ? null : () => load(),
                  child: Text(t('Try again')),
                ),
              ],
              if (!busy && error == null && rows.isEmpty)
                EmptyState(
                  title: t('You’re all caught up'),
                  message: t('New invitations and responses will appear here.'),
                  icon: Icons.notifications_none,
                ),
              ...rows.map((raw) {
                final item = Map<String, dynamic>.from(raw);
                final unread = item['read_at'] == null;
                final date = displayDate(
                  DateTime.fromMillisecondsSinceEpoch(
                    (item['created_at'] as int) * 1000,
                    isUtc: true,
                  ).toIso8601String(),
                );
                final unavailable = item['kind'] == 'INVITED' &&
                    item['invitation_available'] == false;

                return Dismissible(
                    key: ValueKey('notification-${item['id']}'),
                    direction: DismissDirection.endToStart,
                    onDismissed: (_) => clear(item),
                    background: Container(
                      alignment: Alignment.centerRight,
                      padding: const EdgeInsets.only(right: 20),
                      margin: const EdgeInsets.only(bottom: 12),
                      decoration: BoxDecoration(
                          color: SendohColors.tealSoft,
                          borderRadius: BorderRadius.circular(16)),
                      child: Text(t('Clear'),
                          style: const TextStyle(
                              color: SendohColors.teal,
                              fontWeight: FontWeight.w600)),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: SurfaceCard(
                        color: unread
                            ? SendohColors.tealSoft
                            : SendohColors.surface,
                        child: Material(
                          type: MaterialType.transparency,
                          child: ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(
                              unread
                                  ? Icons.mark_email_unread_outlined
                                  : Icons.drafts_outlined,
                              color: SendohColors.teal,
                            ),
                            title: Text(
                              item['title'] as String,
                              style: TextStyle(
                                fontSize: 14,
                                fontWeight:
                                    unread ? FontWeight.w600 : FontWeight.w400,
                              ),
                            ),
                            subtitle: Text(
                              '${item['collection_name']}\n$date'
                              '${unavailable ? '\nInvitation is no longer pending' : ''}',
                            ),
                            trailing: const Icon(Icons.chevron_right),
                            onTap: () => open(item),
                          ),
                        ),
                      ),
                    ));
              }),
              if (cursor != null)
                OutlinedButton(
                  onPressed: busy ? null : () => load(more: true),
                  child: Text(t('Load older updates')),
                ),
            ],
          ),
        ),
      );
}
