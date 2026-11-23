import { Injectable, NotFoundException } from '@nestjs/common';

@Injectable()
export class PatientsService {
  findAll() {
    return [];
  }

  findOne(id: string) {
    if (!id) {
      throw new NotFoundException('Patient not found');
    }
    return { id };
  }

  create(dto: unknown) {
    return dto;
  }

  remove(id: string) {
    return { id, deleted: true };
  }
}
