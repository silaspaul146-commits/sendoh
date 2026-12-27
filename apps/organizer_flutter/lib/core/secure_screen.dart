import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'package:sendoh_organizer/design/design.dart';

/// Screens with codes, payment details and receipts can't be captured:
/// no screenshots, no screen recording, no screen sharing. That last one
/// defeats the "share your screen with me so I can help" scam.
///
/// Test builds can allow screenshots with --dart-define=ALLOW_SCREENSHOTS=true,
/// so the team can still send each other screens.
abstract final class SecureWindowControl {
  static const allowScreenshots = bool.fromEnvironment('ALLOW_SCREENSHOTS');
  static const _channel = MethodChannel('sendoh/secure');
  static int _open = 0;

  static void acquire() {
    if (++_open == 1) _set(true);
  }

  static void release() {
    if (_open > 0 && --_open == 0) _set(false);
  }

  static void _set(bool on) {
    if (allowScreenshots ||
        kIsWeb ||
        defaultTargetPlatform != TargetPlatform.android) {
      return;
    }
    // A missing channel (tests, older builds) must never break a screen.
    _channel.invokeMethod<void>('set', on).catchError((_) {});
  }
}

/// The phone's name for the signed-in phones list ("Galaxy A15").
Future<String?> phoneName() async {
  if (kIsWeb) return null;
  if (defaultTargetPlatform == TargetPlatform.iOS) return 'iPhone';
  if (defaultTargetPlatform != TargetPlatform.android) return null;
  try {
    return await SecureWindowControl._channel.invokeMethod<String>('name');
  } catch (_) {
    return null;
  }
}

String? phonePlatform() => kIsWeb
    ? 'web'
    : switch (defaultTargetPlatform) {
        TargetPlatform.android => 'android',
        TargetPlatform.iOS => 'ios',
        _ => null,
      };

/// Add to a sensitive screen's State: `with SecureWindow<MyScreen>`.
mixin SecureWindow<T extends StatefulWidget> on State<T> {
  @override
  void initState() {
    super.initState();
    SecureWindowControl.acquire();
  }

  @override
  void dispose() {
    SecureWindowControl.release();
    super.dispose();
  }
}

/// When Sendoh leaves the screen (app switcher, another app on top), a plain
/// cover hides balances, names and codes from the recent-apps preview.
class PrivacyCover extends StatefulWidget {
  const PrivacyCover({super.key, required this.child});
  final Widget child;
  @override
  State<PrivacyCover> createState() => _PrivacyCoverState();
}

class _PrivacyCoverState extends State<PrivacyCover>
    with WidgetsBindingObserver {
  bool hidden = false;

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
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // inactive comes first when the switcher opens; resumed lifts the cover.
    final cover = state != AppLifecycleState.resumed;
    if (cover != hidden && mounted) setState(() => hidden = cover);
  }

  @override
  Widget build(BuildContext context) => Stack(children: [
        widget.child,
        if (hidden)
          const Positioned.fill(
              child: ColoredBox(
                  color: SendohColors.canvas,
                  child: Center(child: SendohMark(size: 56)))),
      ]);
}
