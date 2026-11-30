import api from "./api";

export type SearchResultType =
  | "page"
  | "class"
  | "session"
  | "student"
  | "lecturer"
  | "question"
  | "answer"
  | "material";

export type SearchResult = {
  type: SearchResultType;
  id: string;
  title: string;
  subtitle: string;
  href: string;
};

export async function searchEverything(query: string, signal?: AbortSignal): Promise<SearchResult[]> {
  const response = await api.get<{ results: SearchResult[] }>("/search", {
    params: { q: query },
    signal,
  });
  return response.data.results ?? [];
}
