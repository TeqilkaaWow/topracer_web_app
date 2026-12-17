// racing.js — TopRace Z7 клиент

document.addEventListener('DOMContentLoaded', function () {
    // 1. Копирование текста по клику на [data-copy]
    document.querySelectorAll('[data-copy]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            const text = btn.getAttribute('data-copy');
            if (!text) return;
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(text).then(function () {
                    showToast('Скопировано');
                }).catch(function () { fallbackCopy(text); });
            } else {
                fallbackCopy(text);
            }
        });
    });

    // 2. Авто-скрытие обычных алертов (не трогаем temp-password)
    document.querySelectorAll('.alert').forEach(function (alert) {
        if (alert.closest('.temp-password-block')) return;
        setTimeout(function () {
            alert.style.transition = 'opacity 0.5s';
            alert.style.opacity = '0';
            setTimeout(function () { alert.remove(); }, 500);
        }, 7000);
    });

    // 3. Подсветка активной ссылки в навигации
    const path = window.location.pathname;
    document.querySelectorAll('.racing-nav-link').forEach(function (link) {
        const href = link.getAttribute('href') || '';
        if (href !== '/' && path.startsWith(href)) link.classList.add('active');
    });
});

function fallbackCopy(text) {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); showToast('Скопировано'); }
    catch (e) { showToast('Не удалось скопировать'); }
    document.body.removeChild(ta);
}

function showToast(message) {
    let toast = document.getElementById('racing-toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'racing-toast';
        toast.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:linear-gradient(135deg,#00E5FF,#FF2D95);color:#0d0d0d;padding:12px 24px;border-radius:12px;font-weight:700;font-family:Orbitron,sans-serif;z-index:9999;box-shadow:0 6px 24px rgba(0,229,255,0.4);transition:opacity 0.3s;';
        document.body.appendChild(toast);
    }
    toast.textContent = message;
    toast.style.opacity = '1';
    clearTimeout(toast._timer);
    toast._timer = setTimeout(function () { toast.style.opacity = '0'; }, 2000);
}