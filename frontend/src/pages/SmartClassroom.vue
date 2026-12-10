<template>
  <div class="mx-auto w-full max-w-5xl p-4 md:p-6" dir="rtl">
    <header class="mb-6">
      <h1 class="text-xl font-semibold text-gray-900">کلاس هوشمند</h1>
      <p class="mt-2 text-sm text-gray-600">
        برای ورود به کلاس هوشمند، یکی از دوره‌های فعال خود را انتخاب کنید.
      </p>
    </header>

    <div
      v-if="courses.loading"
      class="rounded-lg border border-gray-200 bg-white p-6 text-sm text-gray-500"
    >
      در حال دریافت دوره‌های فعال...
    </div>

    <div
      v-else-if="!courses.data?.length && !loadError"
      class="rounded-lg border border-gray-200 bg-white p-6 text-sm text-gray-600"
    >
      در حال حاضر ثبت‌نام فعال و تأییدشده‌ای برای ورود به کلاس هوشمند ندارید.
    </div>

    <div v-else class="space-y-3">
      <article
        v-for="course in courses.data"
        :key="course.enrollment"
        class="flex flex-col gap-4 rounded-lg border border-gray-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between"
      >
        <div class="min-w-0">
          <h2 class="font-semibold text-gray-900">
            {{ course.course_name || course.course }}
          </h2>
          <p class="mt-1 text-sm text-gray-500">
            {{ course.program || 'دوره آموزشی' }}
            <span v-if="course.academic_term">
              · {{ course.academic_term }}</span
            >
          </p>
        </div>
        <Button
          :loading="launchingCourse === course.course"
          :disabled="Boolean(launchingCourse)"
          @click="launchClass(course.course)"
        >
          ورود به کلاس هوشمند
        </Button>
      </article>
    </div>

    <p
      v-if="loadError || launchError"
      class="mt-4 text-sm text-red-600"
      role="alert"
    >
      {{ launchError || loadError }}
    </p>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { Button, call, createResource } from 'frappe-ui'

const launchError = ref('')
const loadError = ref('')
const launchingCourse = ref('')

const courses = createResource({
  url: 'education.api.openmaic.get_launchable_courses',
  auto: true,
  onError(error) {
    loadError.value =
      error?.messages?.[0] || error?.message || 'دریافت دوره‌ها ناموفق بود.'
  },
})

async function launchClass(course) {
  if (launchingCourse.value) return

  launchError.value = ''
  launchingCourse.value = course

  try {
    const response = await call('education.api.openmaic.create_launch_grant', {
      course,
      return_path: '/classroom',
    })
    const grant = response?.message ?? response
    if (!grant?.grant_code || !grant?.launch_url) {
      throw new Error('پاسخ درگاه ورود کامل نیست. لطفاً دوباره تلاش کنید.')
    }

    const callbackUrl = new URL(grant.launch_url)
    if (callbackUrl.protocol !== 'https:') {
      throw new Error('نشانی کلاس هوشمند باید از اتصال امن HTTPS استفاده کند.')
    }

    // A top-level form POST keeps the one-time grant out of URLs and avoids
    // cross-site fetch/CORS cookie restrictions. OpenMAIC consumes it once.
    const form = document.createElement('form')
    form.method = 'POST'
    form.action = callbackUrl.toString()
    form.acceptCharset = 'UTF-8'
    form.style.display = 'none'

    const input = document.createElement('input')
    input.type = 'hidden'
    input.name = 'grant_code'
    input.value = grant.grant_code
    form.appendChild(input)
    document.body.appendChild(form)
    form.submit()
  } catch (error) {
    launchError.value =
      error?.messages?.[0] ||
      error?.message ||
      'ورود به کلاس هوشمند ناموفق بود.'
    launchingCourse.value = ''
  }
}
</script>
