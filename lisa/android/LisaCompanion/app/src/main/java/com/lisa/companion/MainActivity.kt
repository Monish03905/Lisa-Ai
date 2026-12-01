package com.lisa.companion

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import com.lisa.companion.ui.AppScreen
import com.lisa.companion.ui.MainViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val initialLink = intent?.dataString
        setContent {
            MaterialTheme {
                Surface {
                    val model: MainViewModel = viewModel()
                    val state by model.state.collectAsState()
                    AppScreen(state = state, onPair = model::pair, onRefresh = model::refresh)
                }
            }
        }
        initialLink?.let(::handleDeepLink)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.dataString?.let(::handleDeepLink)
    }

    private fun handleDeepLink(link: String) {
        // lisa://pair?host=...&port=...&code=...
        val uri = android.net.Uri.parse(link)
        if (uri.scheme == "lisa" && uri.host == "pair") {
            val host = uri.getQueryParameter("host") ?: return
            val port = uri.getQueryParameter("port")?.toIntOrNull() ?: 8765
            val code = uri.getQueryParameter("code") ?: return
            PairingBridge.pending = PairingRequest(host, port, code)
        }
    }
}

data class PairingRequest(val host: String, val port: Int, val code: String)

object PairingBridge {
    var pending: PairingRequest? = null
}
