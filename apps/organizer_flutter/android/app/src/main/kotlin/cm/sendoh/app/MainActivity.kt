package cm.sendoh.app

import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity: FlutterActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Recent apps show a blank card, never balances or codes (Android 13+).
        if (Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(false)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // Sensitive screens turn this on: no screenshots, recording or screen sharing.
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "sendoh/secure")
            .setMethodCallHandler { call, result ->
                if (call.method == "set") {
                    if (call.arguments == true) {
                        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
                    } else {
                        window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
                    }
                    result.success(null)
                } else if (call.method == "name") {
                    // For the signed-in phones list: the name the owner gave the
                    // phone, else its make and model.
                    val given = Settings.Global.getString(contentResolver, "device_name")
                    val model = if (Build.MODEL.startsWith(Build.MANUFACTURER, ignoreCase = true))
                        Build.MODEL else "${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}"
                    result.success(if (given.isNullOrBlank()) model else given)
                } else {
                    result.notImplemented()
                }
            }
    }
}
