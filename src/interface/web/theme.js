/* The theme, set before the page is drawn so that it never flashes the other one. */
'use strict';
try {
  const theme = localStorage.getItem('bibliography.theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
} catch (e) { /* this browser keeps nothing: the computer's theme */ }
