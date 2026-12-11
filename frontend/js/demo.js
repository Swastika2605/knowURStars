const steps = [
  {
    title: 'Check whether the frame is usable',
    copy: 'The analyzer looks at focus, noise, sky brightness, star trails, and other image-quality signals. These checks help explain when a photo may be hard to solve.',
  },
  {
    title: 'Compare the star pattern',
    copy: 'The solver compares the relative angles and spacing between detected stars with catalogue patterns. The match can still work when the camera is rotated or the image is scaled.',
  },
  {
    title: 'Read confidence with its evidence',
    copy: 'A useful result shows how many reference stars matched and the geometric residual. Confidence summarizes that evidence; a low or close competing match should be treated as tentative.',
  },
];

const demo = document.getElementById('guided-demo');
if (demo) {
  let currentStep = 0;
  const count = document.getElementById('demo-step-count');
  const title = document.getElementById('demo-step-title');
  const copy = document.getElementById('demo-step-copy');
  const back = document.getElementById('demo-back');
  const next = document.getElementById('demo-next');
  const dots = [...demo.querySelectorAll('[data-step-dot]')];

  const renderStep = () => {
    const step = steps[currentStep];
    demo.dataset.demoStep = String(currentStep + 1);
    count.textContent = `STEP ${currentStep + 1} OF ${steps.length}`;
    title.textContent = step.title;
    copy.textContent = step.copy;
    back.disabled = currentStep === 0;
    next.disabled = currentStep === steps.length - 1;
    next.textContent = currentStep === steps.length - 1 ? 'Walkthrough complete' : 'Next step';
    dots.forEach((dot, index) => {
      dot.classList.toggle('active', index === currentStep);
      dot.classList.toggle('done', index < currentStep);
    });
  };

  back.addEventListener('click', () => {
    if (currentStep > 0) {
      currentStep -= 1;
      renderStep();
    }
  });
  next.addEventListener('click', () => {
    if (currentStep < steps.length - 1) {
      currentStep += 1;
      renderStep();
    }
  });
  renderStep();
}
