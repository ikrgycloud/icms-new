import i18next from 'i18next';
import { initReactI18next } from 'react-i18next';

void i18next.use(initReactI18next).init({
  lng: 'en-IN',
  fallbackLng: 'en-IN',
  resources: {
    'en-IN': { translation: {
      overview: 'Overview',
      directory: 'Organization directory',
      academics: 'Academic structure',
      teaching: 'Course delivery',
      timetable: 'Timetable & attendance',
      progression: 'Academic progression',
      access: 'Users & roles',
      approvals: 'Approvals',
      admissions: 'Admissions',
      students: 'Student records',
      verifyStudentId: 'Verify student ID',
      alumni: 'Alumni directory',
      audit: 'Audit history',
      platform: 'Platform administration',
      signOut: 'Sign out',
    } },
  },
});
