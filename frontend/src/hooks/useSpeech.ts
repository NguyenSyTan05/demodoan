"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export function useSpeech(onTranscriptReady: (text: string) => void) {
  const [isListening, setIsListening] = useState(false);

  const recognitionRef = useRef<any>(null);
  const listeningRef = useRef(false);
  const callbackRef = useRef(onTranscriptReady);
  const transcriptBufferRef = useRef("");

  useEffect(() => {
    callbackRef.current = onTranscriptReady;
  }, [onTranscriptReady]);

  useEffect(() => {
    const SpeechRecognition =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      console.error("Api khong thanh cong");
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = (event: any) => {
      let finalText = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) {
          finalText += result[0].transcript + " ";
        }
      }
      if (finalText.trim()) {
        transcriptBufferRef.current += finalText;
      }
    };

    recognition.onerror = (event: any) => {
      console.log("Loi mic:", event.error);
      if(event.error === "not-allowed" || event.error === "service-not-allowed") {
        listeningRef.current = false;
        setIsListening(false);
      }
    };

    recognition.onend = () => {
      if (listeningRef.current) {
        try {
          recognition.start();
        } catch {}
      }
    };

    recognitionRef.current = recognition;
    const timer = setInterval(() => {
      const text = transcriptBufferRef.current.trim();
      if (text.length > 0) {
        callbackRef.current(text);
        transcriptBufferRef.current = "";
      }
    }, 1500);

    return () => {
      clearInterval(timer);

      try {
        recognition.stop();
      } catch {}
    };
  }, []);

  const startListening = useCallback(() => {
    if (listeningRef.current) return;
    listeningRef.current = true;
    setIsListening(true);
    try {
      recognitionRef.current?.start();
    } catch {}
  }, []);

  const stopListening = useCallback(() => {
    listeningRef.current = false;
    setIsListening(false);
    try {
      recognitionRef.current?.stop();
    } catch {}
  }, []);

  return {
    isListening,
    startListening,
    stopListening,
  };
}