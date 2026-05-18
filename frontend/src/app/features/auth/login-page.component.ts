import { Component, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

import { AuthService } from '../../core/auth.service';

@Component({
  selector: 'app-login-page',
  standalone: true,
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule
  ],
  templateUrl: './login-page.component.html',
  styleUrl: './login-page.component.css'
})
export class LoginPageComponent {
  private readonly fb = inject(FormBuilder);
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);

  readonly loginForm = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]]
  });

  readonly registerForm = this.fb.nonNullable.group({
    full_name: ['', [Validators.required, Validators.minLength(2)]],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]],
    confirm_password: ['', [Validators.required, Validators.minLength(8)]]
  });

  authMode: 'login' | 'register' = 'login';
  isSubmitting = false;
  errorMessage = '';
  successMessage = '';

  switchMode(mode: 'login' | 'register'): void {
    this.authMode = mode;
    this.errorMessage = '';
    this.successMessage = '';
  }

  submitLogin(): void {
    if (this.loginForm.invalid) {
      this.loginForm.markAllAsTouched();
      return;
    }

    this.isSubmitting = true;
    this.errorMessage = '';
    this.successMessage = '';

    this.authService.login(this.loginForm.getRawValue()).subscribe({
      next: (response) => {
        this.authService.persistToken(response);
        this.router.navigate(['/dashboard']);
      },
      error: (error: HttpErrorResponse) => {
        this.errorMessage = this.resolveErrorMessage(
          error,
          'Authentication failed. Check your credentials.'
        );
        this.isSubmitting = false;
      },
      complete: () => {
        this.isSubmitting = false;
      }
    });
  }

  submitRegistration(): void {
    if (this.registerForm.invalid) {
      this.registerForm.markAllAsTouched();
      return;
    }

    const formValue = this.registerForm.getRawValue();
    if (formValue.password !== formValue.confirm_password) {
      this.errorMessage = 'Password and confirm password must match.';
      return;
    }

    this.isSubmitting = true;
    this.errorMessage = '';
    this.successMessage = '';

    this.authService.register({
      full_name: formValue.full_name,
      email: formValue.email,
      password: formValue.password
    }).subscribe({
      next: () => {
        this.successMessage = 'Registration successful. You can now sign in.';
        this.registerForm.reset({
          full_name: '',
          email: '',
          password: '',
          confirm_password: ''
        });
        this.authMode = 'login';
        this.loginForm.patchValue({ email: formValue.email, password: '' });
      },
      error: (error: HttpErrorResponse) => {
        this.errorMessage = this.resolveErrorMessage(
          error,
          'Registration failed. Please verify the details and try again.'
        );
        this.isSubmitting = false;
      },
      complete: () => {
        this.isSubmitting = false;
      }
    });
  }

  private resolveErrorMessage(error: HttpErrorResponse, fallback: string): string {
    const serverDetail = this.extractServerDetail(error);
    if (serverDetail) {
      return serverDetail;
    }

    switch (error.status) {
      case 0:
        return 'Unable to reach the authentication service. Verify that the frontend proxy and backend API are running.';
      case 401:
        return 'Invalid email or password.';
      case 403:
        return 'Your account does not have access to this workspace.';
      case 500:
        return 'Authentication failed due to an unexpected server error.';
      case 503:
        return 'Authentication service is temporarily unavailable because the Oracle database connection failed.';
      default:
        break;
    }

    if (typeof error.message === 'string' && error.message.trim()) {
      return error.message;
    }

    return fallback;
  }

  private extractServerDetail(error: HttpErrorResponse): string {
    if (typeof error.error?.detail === 'string' && error.error.detail.trim()) {
      return error.error.detail;
    }

    if (typeof error.error === 'string') {
      const trimmed = error.error.trim();
      if (!trimmed) {
        return '';
      }

      if (this.looksLikeHtmlResponse(trimmed)) {
        return '';
      }

      try {
        const parsed = JSON.parse(trimmed) as { detail?: unknown };
        if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
          return parsed.detail;
        }
      } catch {
        return trimmed;
      }
    }

    return '';
  }

  private looksLikeHtmlResponse(value: string): boolean {
    const normalized = value.toLowerCase();
    return normalized.includes('<html') || normalized.includes('<!doctype html');
  }
}
