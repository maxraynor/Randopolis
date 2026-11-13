window.addEventListener('load', () => {
    const cookieNoticeShown = localStorage.getItem('cookieNotice');
    if (cookieNoticeShown) { return; }

    const cookieNotice = document.createElement('div');
    cookieNotice.innerText = "Ce site utilise des cookies pour mémoriser les jeux auxquels vous jouez.";
    cookieNotice.setAttribute('id', 'cookie-notice');
    const closeButton = document.createElement('button');
    closeButton.setAttribute('id', 'close-button');
    closeButton.type = 'button';
    closeButton.setAttribute('aria-label', 'Fermer l’avis sur les cookies');
    closeButton.textContent = '×';
    cookieNotice.appendChild(closeButton);
    document.body.appendChild(cookieNotice);
    cookieNotice.addEventListener('click', () => {
        localStorage.setItem('cookieNotice', "1");
        document.body.removeChild(cookieNotice);
    });
});
