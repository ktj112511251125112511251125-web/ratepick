package com.example.ratepick // Replace with your actual project package.

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import android.webkit.WebView
import android.webkit.WebViewClient
import android.webkit.WebResourceRequest

class MainActivity : Activity() {
    private lateinit var web: WebView
    private val site = "https://YOUR_GITHUB_ID.github.io/ratepick/"
    private val host = "YOUR_GITHUB_ID.github.io"
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val uri = request.url
                if (uri.scheme == "https" && uri.host.equals(host, ignoreCase = true) && (uri.path ?: "").startsWith("/ratepick/")) return false
                if (uri.scheme == "https") {
                    try { startActivity(Intent(Intent.ACTION_VIEW, uri)) } catch (_: Exception) { }
                }
                return true
            }
        }
        setContentView(web)
        web.loadUrl(site)
    }
    override fun onDestroy() { web.destroy(); super.onDestroy() }
}
