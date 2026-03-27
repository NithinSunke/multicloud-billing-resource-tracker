import { Routes } from '@angular/router';

import { authGuard } from './core/auth.guard';
import { guestGuard } from './core/guest.guard';
import { AccountsPageComponent } from './features/accounts/accounts-page.component';
import { DashboardPageComponent } from './features/dashboard/dashboard-page.component';
import { LoginPageComponent } from './features/auth/login-page.component';
import { MainLayoutComponent } from './layout/main-layout.component';

export const appRoutes: Routes = [
  {
    path: '',
    component: MainLayoutComponent,
    canActivate: [authGuard],
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
      { path: 'dashboard', component: DashboardPageComponent, data: { pageMode: 'charts' } },
      { path: 'workspace', component: DashboardPageComponent, data: { pageMode: 'workspace' } },
      { path: 'accounts', component: AccountsPageComponent }
    ]
  },
  { path: 'login', canActivate: [guestGuard], component: LoginPageComponent },
  { path: '**', redirectTo: '' }
];
