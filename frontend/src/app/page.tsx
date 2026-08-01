"use client";

import { useState, useCallback } from "react";
import { useSpeech } from "../hooks/useSpeech";

const DEEPL_API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function MeetingRoom() {
  const [speechText, setSpeechText] = useState("");
  const [subtitleText, setSubtitleText] = useState("");

  const handleTranscriptReady = useCallback(async (text: string) => {
    setSpeechText(text);

    try {
      const res = await fetch(`${DEEPL_API_URL}/translate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });

      if (!res.ok) {
        console.error("Lỗi dịch:", res.status, await res.text());
        return;
      }

      const data = await res.json();
      setSubtitleText(data.translated_text); 
    } catch (e) {
      console.error(e);
    }
  }, []);

  const { isListening, startListening, stopListening } =
    useSpeech(handleTranscriptReady);

  const toggleMic = () => {
    if (isListening) {
      stopListening();
    } else {
      startListening();
    }
  };

  return (
    <main className="flex flex-col h-screen bg-gray-900 text-white p-4">
      <header className="flex justify-between items-center mb-4 p-4 bg-gray-800 rounded-xl">
        <h1 className="text-xl font-bold text-blue-400">
          Live Translate Meeting
        </h1>

        <button
          onClick={toggleMic}
          className={`px-6 py-2 rounded-lg font-bold transition ${
            isListening
              ? "bg-green-600 hover:bg-green-600"
              : "bg-red-600 hover:bg-red-600"
          }`}
        >
          {isListening ? "Mic On" : "Mic Off"}
        </button>
      </header>

      <div className="flex-1 grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
        <div className="bg-gray-800 rounded-xl border border-gray-700 relative">
          <div className="absolute top-2 left-2 bg-black/50 px-2 py-1 rounded">
            Bạn
          </div>
          <div className="flex items-center justify-center h-full text-gray-500">
            [Camera]
          </div>
        </div>
        <div className="bg-gray-800 rounded-xl border border-gray-700 relative">
          <div className="absolute top-2 left-2 bg-black/50 px-2 py-1 rounded">
            Đối tác
          </div>
          <div className="flex items-center justify-center h-full text-gray-500">
            [Camera]
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 h-40">
        <div className="bg-gray-800 rounded-xl border border-gray-700 p-4 overflow-y-auto">
          <h2 className="text-sm text-yellow-400 font-bold mb-1">
            Transcript
          </h2>
          <p className="whitespace-pre-wrap text-base text-gray-300">
            {speechText}
          </p>
        </div>
        <div className="bg-gray-800 rounded-xl border border-indigo-500 p-4 overflow-y-auto">
          <h2 className="text-sm text-green-400 font-bold mb-1">
            Subtitles
          </h2>
          <p className="whitespace-pre-wrap text-xl text-green-200 font-medium">
            {subtitleText}
          </p>
        </div>
      </div>
    </main>
  );
}