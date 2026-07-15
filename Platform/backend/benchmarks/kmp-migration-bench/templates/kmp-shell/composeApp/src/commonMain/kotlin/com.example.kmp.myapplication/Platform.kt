package com.example.kmp.myapplication

interface Platform {
    val name: String
}

expect fun getPlatform(): Platform

