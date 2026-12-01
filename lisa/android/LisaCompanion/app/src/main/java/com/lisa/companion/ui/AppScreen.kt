package com.lisa.companion.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable
fun AppScreen(
    state: UiState,
    onPair: (String, Int, String, String) -> Unit,
    onRefresh: () -> Unit,
) {
    var host by remember { mutableStateOf("127.0.0.1") }
    var port by remember { mutableStateOf("8765") }
    var code by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("My phone") }

    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Text("Lisa Companion", style = MaterialTheme.typography.headlineSmall)
        Text(if (state.paired) "Paired with ${state.host}" else "Not paired", style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(12.dp))

        if (!state.paired) {
            OutlinedTextField(host, { host = it }, label = { Text("Laptop host") }, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            Row {
                OutlinedTextField(port, { port = it }, label = { Text("Port") }, modifier = Modifier.width(120.dp))
                Spacer(Modifier.width(8.dp))
                OutlinedTextField(code, { code = it }, label = { Text("Pairing code") }, modifier = Modifier.weight(1f))
            }
            Spacer(Modifier.height(8.dp))
            OutlinedTextField(name, { name = it }, label = { Text("Device name") }, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(12.dp))
            Button(
                onClick = { onPair(host, port.toIntOrNull() ?: 8765, code, name) },
                enabled = code.isNotBlank() && !state.pairing,
            ) { Text(if (state.pairing) "Pairing…" else "Pair with laptop") }
        } else {
            Row {
                Button(onClick = onRefresh) { Text("Refresh") }
            }
            Spacer(Modifier.height(12.dp))
            LazyColumn(Modifier.fillMaxSize()) {
                items(state.messages) { message ->
                    Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text(message.title, style = MaterialTheme.typography.labelLarge)
                            Text(message.text, style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
            }
        }
        if (state.status.isNotBlank()) {
            Spacer(Modifier.height(8.dp))
            Text(state.status, style = MaterialTheme.typography.bodySmall)
        }
    }
}
