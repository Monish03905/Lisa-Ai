package com.lisa.companion.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.lisa.companion.data.DeviceStore
import com.lisa.companion.data.LisaApi
import com.lisa.companion.data.LisaMessage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class UiState(
    val paired: Boolean = false,
    val host: String = "",
    val messages: List<LisaMessage> = emptyList(),
    val status: String = "",
    val pairing: Boolean = false,
)

class MainViewModel(application: Application) : AndroidViewModel(application) {
    private val store = DeviceStore(application)
    private val api = LisaApi(store)
    private val _state = MutableStateFlow(
        UiState(paired = store.isPaired(), host = "${store.host}:${store.port}")
    )
    val state: StateFlow<UiState> = _state

    fun pair(host: String, port: Int, code: String, name: String) {
        _state.value = _state.value.copy(pairing = true, status = "Pairing…")
        store.host = host.trim()
        store.port = port
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) { api.pair(code.trim(), name.ifBlank { "Phone" }) }
            result.onSuccess {
                _state.value = _state.value.copy(
                    paired = true,
                    pairing = false,
                    host = "${store.host}:${store.port}",
                    status = "Paired as ${it.name}",
                )
            }.onFailure {
                _state.value = _state.value.copy(pairing = false, status = it.message ?: "Pairing failed")
            }
        }
    }

    fun refresh() {
        if (!store.isPaired()) return
        viewModelScope.launch {
            val since = _state.value.messages.maxOfOrNull { it.id } ?: 0
            val result = withContext(Dispatchers.IO) { api.fetchMessages(since) }
            result.onSuccess { incoming ->
                if (incoming.isNotEmpty()) {
                    _state.value = _state.value.copy(
                        messages = (_state.value.messages + incoming).takeLast(200),
                        status = "Updated ${System.currentTimeMillis()}",
                    )
                }
            }.onFailure {
                _state.value = _state.value.copy(status = it.message ?: "Connection failed")
            }
        }
    }

    fun unpair() {
        store.clear()
        _state.value = UiState()
    }
}
