import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, catchError, throwError } from 'rxjs';

import { apiConfig } from './api.config';

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  full_name: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user_email: string;
}

export interface AuthenticatedUser {
  user_id: number;
  email: string;
  full_name: string;
  is_active: string;
}

export interface RegistrationResponse {
  message: string;
  user: AuthenticatedUser;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly accessTokenSignal = signal(localStorage.getItem('mct_access_token'));
  private readonly userEmailSignal = signal(localStorage.getItem('mct_user_email'));

  readonly isAuthenticated = computed(() => Boolean(this.accessTokenSignal()));
  readonly userEmail = computed(() => this.userEmailSignal() ?? '');

  register(payload: RegisterRequest): Observable<RegistrationResponse> {
    return this.postWithFallback<RegistrationResponse>('/auth/register', payload);
  }

  login(payload: LoginRequest): Observable<TokenResponse> {
    return this.postWithFallback<TokenResponse>('/auth/login', payload);
  }

  getCurrentUser(): Observable<AuthenticatedUser> {
    return this.getWithFallback<AuthenticatedUser>('/auth/me');
  }

  persistToken(token: TokenResponse): void {
    localStorage.setItem('mct_access_token', token.access_token);
    localStorage.setItem('mct_user_email', token.user_email);
    this.accessTokenSignal.set(token.access_token);
    this.userEmailSignal.set(token.user_email);
  }

  logout(): void {
    localStorage.removeItem('mct_access_token');
    localStorage.removeItem('mct_user_email');
    this.accessTokenSignal.set(null);
    this.userEmailSignal.set(null);
  }

  private postWithFallback<T>(path: string, payload: unknown): Observable<T> {
    return this.http.post<T>(`${apiConfig.baseUrl}${path}`, payload).pipe(
      catchError((error: HttpErrorResponse) => {
        if (!this.shouldRetryAgainstDirectBackend(error)) {
          return throwError(() => error);
        }
        return this.http.post<T>(`${apiConfig.directBaseUrl}${path}`, payload);
      })
    );
  }

  private getWithFallback<T>(path: string): Observable<T> {
    return this.http.get<T>(`${apiConfig.baseUrl}${path}`).pipe(
      catchError((error: HttpErrorResponse) => {
        if (!this.shouldRetryAgainstDirectBackend(error)) {
          return throwError(() => error);
        }
        return this.http.get<T>(`${apiConfig.directBaseUrl}${path}`);
      })
    );
  }

  private shouldRetryAgainstDirectBackend(error: HttpErrorResponse): boolean {
    const requestUrl = error.url ?? '';
    const isProxyRequest = requestUrl.startsWith(window.location.origin) && requestUrl.includes('/api/v1/');
    return isProxyRequest && (error.status === 404 || error.status === 0);
  }
}
