import 'package:sendoh_organizer/core/i18n.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:local_auth/local_auth.dart';
import 'package:local_auth/error_codes.dart' as auth_error;
import 'package:sendoh_organizer/core/session_store.dart';

bool deviceAuthenticationActive = false;
Future<bool> authenticateDevice(String reason) async {
  if (deviceAuthenticationActive) return false;
  deviceAuthenticationActive = true;
  try {
    return await LocalAuthentication().authenticate(
      localizedReason: reason,
      options: const AuthenticationOptions(stickyAuth: true),
    );
  } finally {
    deviceAuthenticationActive = false;
  }
}

/// Before money moves, the phone's own lock confirms it is the owner:
/// fingerprint, face or the phone's PIN. On by default. A phone with no screen
/// lock has nothing to ask, so the payment goes ahead.
Future<bool> confirmWithDevice(String reason) => paymentUnlock(reason);

/// Tests replace this; the app always uses the phone's lock.
@visibleForTesting
Future<bool> Function(String reason) paymentUnlock = _askThePhone;

Future<bool> _askThePhone(String reason) async {
  try {
    if (!await SessionStore.payUnlock()) return true;
  } catch (_) {
    // Storage unavailable: still ask.
  }
  try {
    if (!await LocalAuthentication().isDeviceSupported()) return true;
  } catch (_) {
    return true; // No lock support on this device (or in tests).
  }
  try {
    return await authenticateDevice(reason);
  } on PlatformException catch (e) {
    return e.code == auth_error.passcodeNotSet ||
        e.code == auth_error.notAvailable;
  }
}

/// How long Sendoh can be in the background before it asks to unlock again.
const lockAfter = Duration(minutes: 2);

/// Device authentication unlocks an existing session; it never creates an account.
class DeviceLock extends StatefulWidget {
  const DeviceLock({super.key, required this.child, required this.onSignIn});
  final Widget child;
  final VoidCallback onSignIn;
  @override
  State<DeviceLock> createState() => _DeviceLockState();
}

class _DeviceLockState extends State<DeviceLock> with WidgetsBindingObserver {
  bool locked = false, checking = false;
  String? error;
  DateTime? leftAt;
  bool lockEnabled = false;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) async {
    // A quick trip to Mobile Money, the camera or another app doesn't lock;
    // a few minutes away does.
    if (state == AppLifecycleState.paused &&
        !checking &&
        !deviceAuthenticationActive) {
      leftAt ??= DateTime.now();
      // Read now, so coming back decides at once: no flash of the content.
      lockEnabled = await SessionStore.locked().catchError((_) => false);
    } else if (state == AppLifecycleState.resumed) {
      final away = leftAt;
      leftAt = null;
      if (away != null &&
          lockEnabled &&
          !locked &&
          DateTime.now().difference(away) >= lockAfter) {
        setState(() => locked = true);
      }
    }
  }

  Future<void> unlock() async {
    setState(() {
      checking = true;
      error = null;
    });
    try {
      final ok = await authenticateDevice(t('Unlock your Sendoh account'));
      if (mounted && ok) setState(() => locked = false);
    } catch (_) {
      if (mounted) {
        setState(
          () => error = t(
              'Could not unlock. Try again using your fingerprint or device PIN.'),
        );
      }
    } finally {
      if (mounted) setState(() => checking = false);
    }
  }

  @override
  Widget build(BuildContext context) => Stack(
        fit: StackFit.expand,
        children: [
          Offstage(offstage: locked, child: widget.child),
          if (locked)
            Positioned.fill(
              child: Scaffold(
                body: SafeArea(
                  child: Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.lock_outline, size: 48),
                          const SizedBox(height: 16),
                          Text(t('Welcome back to Sendoh')),
                          if (error != null) Text(error!),
                          const SizedBox(height: 24),
                          FilledButton(
                            onPressed: checking ? null : unlock,
                            child: Text(t('Unlock')),
                          ),
                          Padding(
                            padding: EdgeInsets.only(top: 12),
                            child: Text(
                              t('Use your fingerprint, face, or device PIN.'),
                              textAlign: TextAlign.center,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      );
}
