document.addEventListener('submit', function (event) {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.matches('[data-loading-form]')) {
        return;
    }

    const submitButton = event.submitter || form.querySelector('button[type="submit"]');
    if (!submitButton || submitButton.disabled) {
        return;
    }

    submitButton.disabled = true;
    submitButton.setAttribute('aria-busy', 'true');
    if (submitButton.dataset.loadingText) {
        submitButton.textContent = submitButton.dataset.loadingText;
    }
});
