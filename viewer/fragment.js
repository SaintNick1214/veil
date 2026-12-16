'use strict'
// Remove bearer data before initializing the page. Never send it to the host.
let pendingWatch=/^#(?:watch|odrm)=/.test(location.hash)?location.href:''
if(location.hash||location.search)history.replaceState(null,'',location.pathname)
