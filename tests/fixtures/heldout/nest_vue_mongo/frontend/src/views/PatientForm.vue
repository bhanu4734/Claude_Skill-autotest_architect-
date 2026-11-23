<template>
  <form @submit.prevent="save">
    <label for="pname">Full name</label>
    <input id="pname" v-model="form.name" type="text" required maxlength="80" />
    <label for="pemail">Email</label>
    <input id="pemail" v-model="form.email" type="email" />
    <label for="page">Age</label>
    <input id="page" v-model.number="form.age" type="number" min="0" max="120" />
    <button type="submit">Save patient</button>
  </form>
</template>

<script setup lang="ts">
import { reactive } from 'vue';
import { createPatient } from '../api/patients';

const form = reactive({ name: '', email: '', age: 0 });

async function save() {
  await createPatient(form);
}
</script>
