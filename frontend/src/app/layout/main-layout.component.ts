import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatToolbarModule } from '@angular/material/toolbar';

import { AuthService } from '../core/auth.service';

interface NavItem {
  label: string;
  route: string;
  icon: string;
  description: string;
  shortDescription: string;
  exact?: boolean;
}

@Component({
  selector: 'app-main-layout',
  standalone: true,
  imports: [
    CommonModule,
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    MatButtonModule,
    MatToolbarModule
  ],
  templateUrl: './main-layout.component.html',
  styleUrl: './main-layout.component.css'
})
export class MainLayoutComponent {
  private readonly router = inject(Router);
  readonly authService = inject(AuthService);
  readonly navItems: NavItem[] = [
    {
      label: 'Charts Dashboard',
      route: '/dashboard',
      icon: 'dashboard',
      description: 'Primary analytics and chart view',
      shortDescription: 'Analytics'
    },
    {
      label: 'Operations Workspace',
      route: '/workspace',
      icon: 'analytics',
      description: 'Actions, health, and drilldowns',
      shortDescription: 'Workspace'
    },
    {
      label: 'Cloud Accounts',
      route: '/accounts',
      icon: 'cloud_sync',
      description: 'Provider connections and inventory',
      shortDescription: 'Accounts'
    }
  ];

  logout(): void {
    this.authService.logout();
    this.router.navigate(['/login'], { replaceUrl: true });
  }
}
