import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export type AgentMode = 'chat' | 'tools' | 'research';

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  mode: AgentMode;
  timestamp: Date;
  loading?: boolean;
  error?: boolean;
  metadata?: Record<string, string>;
}

export interface HistoryItem { role: 'user' | 'assistant'; content: string; }

export interface ChatResponse   { reply: string; model: string; }
export interface ToolsResponse  { reply: string; }
export interface ResearchResponse {
  topic: string;
  plan: string;
  research: string;
  article: string;
}

@Injectable({ providedIn: 'root' })
export class LangApiService {
  private http = inject(HttpClient);
  private base = '/api';

  chat(message: string, history: HistoryItem[] = []): Observable<ChatResponse> {
    return this.http.post<ChatResponse>(`${this.base}/chat`, { message, history });
  }

  tools(message: string, history: HistoryItem[] = []): Observable<ToolsResponse> {
    return this.http.post<ToolsResponse>(`${this.base}/tools`, { message, history });
  }

  research(topic: string): Observable<ResearchResponse> {
    return this.http.post<ResearchResponse>(`${this.base}/research`, { topic });
  }

  health(): Observable<{ status: string }> {
    return this.http.get<{ status: string }>(`${this.base}/health`);
  }
}
