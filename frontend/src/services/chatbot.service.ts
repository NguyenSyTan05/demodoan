import api from "./api";

export type ChatbotAction = { label: string; href: string };
export type ChatbotReply = {
  reply: string;
  actions: ChatbotAction[];
  suggestions: string[];
};

export async function sendChatbotMessage(
  message: string,
  language: "vi" | "en",
): Promise<ChatbotReply> {
  const response = await api.post<ChatbotReply>("/chatbot/message", { message, language });
  return response.data;
}

export async function fetchChatbotSuggestions(language: "vi" | "en"): Promise<string[]> {
  const response = await api.get<{ suggestions: string[] }>("/chatbot/suggestions", {
    params: { language },
  });
  return response.data.suggestions ?? [];
}
